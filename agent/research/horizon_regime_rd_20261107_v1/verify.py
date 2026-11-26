"""Independent checks of recorded native artifacts, never hypothetical fills."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sqlite3
from itertools import product

import numpy as np
import pandas as pd
import yaml

from prepare import HERE, read, save, sha


def audit_account(row, prepared, protocol, db):
    run = Path(row["run_dir"])
    cfg = read(run / "config.json")
    provenance = read(run / "research_provenance.json")
    for file, key in [("config.json", "config_sha256"), ("code/signal_engine.py", "signal_sha256"), ("data_bridge.yaml", "bridge_sha256")]:
        assert sha(run / file) == provenance[key]
    receipt = read(run / "backtest_tool_receipt.json")
    benches = db.execute("SELECT * FROM bench_history WHERE artifact_id=?", (row["artifact_id"],)).fetchall()
    state = read(run / "state.json")["status"]
    if row["status"] != "ok":
        assert state == "failed" or state == "failure", state
        assert not benches and receipt["bench_record"]["status"] == "skipped"
        text = receipt.get("stderr", "") + "\n" + receipt.get("stdout", "")
        errors = [line for line in text.splitlines() if line.startswith(("ValueError:", "RuntimeError:"))]
        return {**row, "complete": False, "failure_reason": errors[-1] if errors else text[-1000:], "return_evidence": "UNKNOWN"}
    assert receipt["status"] == "ok" and state == "success"
    assert len(benches) == 1 and benches[0]["run_dir"] == str(run) and benches[0]["bench_type"] == "initial"
    assert row["bench"]["status"] == "recorded"
    card = read(run / "run_card.json")
    assert card["backtest"]["initial_cash"] == cfg["initial_cash"]
    assert card["backtest"]["end_date"] == cfg["end_date"]
    artifacts = run / "artifacts"
    equity = pd.read_csv(artifacts / "equity.csv", index_col=0, parse_dates=True)
    targets = pd.read_csv(artifacts / "target_positions.csv", index_col=0, parse_dates=True)
    metric = pd.read_csv(artifacts / "metrics.csv").iloc[0]
    rules = protocol["markets"][row["market"]]
    assert str(equity.index[0].date()) == rules["start"] and str(equity.index[-1].date()) == rules["end"]
    sources = yaml.safe_load((run / "data_bridge.yaml").read_text())["sources"]
    data = {s["symbol"]: pd.read_csv(s["path"], index_col=0, parse_dates=True) for s in sources}
    field = f"score_{row['horizon']}_{row['policy']}"
    dates = prepared["calendars"][str(row["horizon"])]["decisions"]
    executions = prepared["calendars"][str(row["horizon"])]["executions"]
    assert cfg["rebalance_mask"] == executions
    # An independent scalar lexicographic sort verifies ties and next-session
    # target timing across the entire output, including non-rebalance days.
    expected = pd.DataFrame(np.nan, index=targets.index, columns=targets.columns)
    for decision, execution in zip(dates, executions, strict=True):
        values = {s: f.loc[decision, field] for s, f in data.items() if pd.Timestamp(decision) in f.index}
        ordered = sorted((s for s, value in values.items() if pd.notna(value)), key=lambda s: (-values[s], s))
        selected = ordered[:rules["top_k"]] if len(ordered) >= rules["top_k"] else []
        expected.loc[execution] = 0.0
        expected.loc[execution, selected] = rules["budget"] / rules["top_k"]
    expected = expected.ffill().fillna(0.0)
    target_error = float((expected - targets).abs().to_numpy().max())
    assert target_error < 1e-10, (row["key"], target_error)
    prefix = row["market"].lower()
    fills = [json.loads(line) for line in (artifacts / "fills.jsonl").read_text().splitlines()]
    by_day = defaultdict(list)
    for fill in fills:
        by_day[fill["timestamp"][:10]].append(fill)
    actions = defaultdict(list)
    for action in read(artifacts / "corporate_action_journal.json"):
        actions[action["processed_session"]].append(action)
    cash_journal = {r["date"]: r for r in read(artifacts / "cash_account_journal.json")}
    settlement = pd.to_datetime(cfg[prefix + "_settlement_dates"])
    held = defaultdict(float)
    cash = float(cfg["initial_cash"])
    claims = []
    nav_errors, cash_errors, gross = [], [], []
    fees = slippage = notional = 0.0
    max_participation = 0.0

    def due(day):
        lag = 2 if prefix == "hk" or day < "2024-05-28" else 1
        return str(settlement[settlement > pd.Timestamp(day)][lag - 1].date())

    def unavailable(day):
        return sum(amount for pay, amount in claims if pay is None or day <= pay)

    def accrue(amount, pay):
        nonlocal cash
        if pay is None and row["claim"] == "zero":
            amount = 0.0
        cash += amount
        claims.append((pay, amount))

    for ts, nav in equity.iterrows():
        day = str(ts.date())
        for action in actions[day]:
            symbol = action["symbol"]
            quantity = held[symbol]
            assert abs(quantity - action["held_size"]) < 1e-6
            if action["kind"] == "dividend":
                accrue(quantity * float(action["amount"]), action.get("pay_date"))
            elif action["kind"] == "split":
                held[symbol] *= float(action["ratio"])
                if action.get("fractional_size"):
                    held[symbol] -= action["fractional_size"]
                    accrue(action["fractional_size"] * action["modeled_fractional_price"] - action["modeled_fractional_fee"], due(day))
                    fees += action["modeled_fractional_fee"]
            else:
                if action["kind"] == "merger":
                    held[symbol] = 0
                if action.get("child"):
                    held[action["child"]] += quantity * float(action["ratio"])
                if float(action.get("amount", 0)):
                    accrue(quantity * float(action["amount"]), action.get("pay_date"))
        used = defaultdict(float)
        for fill in by_day[day]:
            symbol, qty = fill["symbol"], fill["signed_quantity"]
            terminal = fill["reason"] == "end_of_backtest"
            action_fill = fill["reason"] == "modeled_delivered_share_sale"
            if not terminal and not action_fill:
                assert day in cfg["rebalance_mask"]
                lot = cfg["hk_lot_sizes"][symbol] if prefix == "hk" else 1
                assert abs(qty / lot - round(qty / lot)) < 1e-7
            price = float(data[symbol].loc[ts, "close" if terminal else "open"])
            expected_price = price * (1 + math.copysign(cfg["slippage_" + prefix], qty))
            assert abs(expected_price - fill["execution_price"]) < 1e-7
            value = qty * fill["execution_price"]
            rate = cfg["hk_all_in_fee_bps"] / 10000 if prefix == "hk" else cfg["us_commission"]
            minimum = cfg["hk_minimum_fee"] if prefix == "hk" else cfg["us_minimum_fee"]
            fee = max(abs(value) * rate, minimum)
            assert abs(fee - fill["fee"]) < 1e-6
            assert abs(abs(value) - fill["notional"]) < 1e-6
            if prefix == "hk":
                previous = data[symbol].index[data[symbol].index.get_loc(ts) - 1]
                capacity = float(data[symbol].loc[previous, "volume"]) * cfg["equity_max_previous_volume_fraction"]
                used[symbol] += abs(qty)
                assert used[symbol] <= capacity + 1e-8 and data[symbol].loc[ts, "volume"] > 0
                max_participation = max(max_participation, used[symbol] / capacity)
            if qty > 0:
                assert cash - unavailable(day) + 1e-6 >= value + fee
            else:
                claims.append((due(day), -value - fee))
            cash -= value + fee
            held[symbol] += qty
            assert held[symbol] > -1e-6
            fees += fee
            slippage += abs(qty) * abs(fill["execution_price"] - price)
            notional += abs(value)
        marks = sum(qty * float(data[symbol].loc[ts, "close"]) for symbol, qty in held.items() if qty > 1e-8)
        nav_errors.append(abs(cash + marks - nav.equity))
        gross.append(marks / nav.equity)
        if ts != equity.index[-1]:  # terminal journal precedes close-out fills
            journal = cash_journal[day]
            cash_errors += [abs(cash - journal["capital_including_claims"]),
                            abs(cash - unavailable(day) - journal["available_cash"])]
    assert max(nav_errors) < 1e-5 and max(cash_errors, default=0) < 1e-5
    assert all(abs(qty) < 1e-7 for qty in held.values())
    values = np.r_[cfg["initial_cash"], equity.equity.to_numpy()]
    returns = values[1:] / values[:-1] - 1
    drawdown = float((values / np.maximum.accumulate(values) - 1).min())
    total = float(values[-1] / values[0] - 1)
    annual = float((1 + total) ** (252 / len(equity)) - 1)
    sharpe = float(returns.mean() / (returns.std(ddof=1) + 1e-10) * np.sqrt(252))
    for name, measured in [("total_return", total), ("annual_return", annual), ("max_drawdown", drawdown), ("sharpe", sharpe)]:
        assert abs(metric[name] - measured) < 2e-6, (row["key"], name)
        if name in benches[0].keys():
            assert abs(benches[0][name] - measured) < 2e-6
    split = pd.Timestamp(rules["replay_split"])
    segments = {}
    for name, portion in [("train", equity.loc[equity.index < split]), ("replay", equity.loc[equity.index >= split])]:
        prior = equity.loc[equity.index < portion.index[0]]
        seed = float(prior.equity.iloc[-1]) if len(prior) else cfg["initial_cash"]
        path = np.r_[seed, portion.equity.to_numpy()]
        segments[name] = {"total_return": float(path[-1] / seed - 1),
                          "max_drawdown": float((path / np.maximum.accumulate(path) - 1).min())}
    return {
        **row, "complete": True, "final_value": float(values[-1]), "total_return": total,
        "calendar_cagr": float((1 + total) ** (365.25 / (equity.index[-1] - equity.index[0]).days) - 1),
        "native_annual_return": annual, "max_drawdown": drawdown, "sharpe": sharpe,
        "fees": fees, "modeled_slippage": slippage, "two_sided_notional": notional,
        "average_gross_exposure": float(np.mean(gross)), "fill_count": len(fills), "equity_rows": len(equity),
        "target_cells_checked": int(targets.size), "max_target_error": target_error,
        "max_nav_error": max(nav_errors), "max_cash_error": max(cash_errors, default=0),
        "hk_max_capacity_fraction_of_limit": max_participation if prefix == "hk" else None,
        "average_closed_trade_holding_days": float(metric.avg_holding_days), "segments": segments,
        "independent_oos": False, "deployment_qualified": False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    prep_dir = HERE / "runtime" / args.prepared
    prep = read(prep_dir / "prepared.json")
    manifest = read(out / "batch_manifest.json")
    assert sha(prep_dir / "prepared.json") == manifest["prepared_sha256"]
    for path, digest in manifest["source_hashes"].items():
        assert sha(path) == digest
    for path, digest in prep["source_and_input_hashes"].items():
        assert sha(path) == digest
    for market in prep["markets"].values():
        for path, digest in market["input_hashes"].items():
            assert sha(path) == digest
    protocol = read(out / "protocol.json")
    rows = read(out / "accounts.json")
    expected_grid = set(product(manifest["markets"], protocol["native_account_horizons"], protocol["policies"],
                                ("standard", "stress"), ("gross", "zero")))
    actual_grid = {(r["market"], r["horizon"], r["policy"], r["cost"], r["claim"]) for r in rows}
    assert len(rows) == len(expected_grid) and actual_grid == expected_grid
    hypotheses = {h["hypothesis_id"]: h for h in read(out / "hypotheses.json")}
    results = []
    with sqlite3.connect((out / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in rows:
            run = Path(row["run_dir"])
            assert sha(run / "data_bridge.yaml") == prep["markets"][row["market"]]["bridge_sha256"]
            result = audit_account(row, prep["markets"][row["market"]], protocol, db)
            if result["complete"]:
                assert any(card["backtest_run_dir"] == row["run_dir"] for card in hypotheses[row["hypothesis_id"]]["run_cards"])
            results.append(result)
            save(out / "verification_partial.json", {"accounts": results})
            print("VERIFIED", row["key"], result["complete"], result.get("failure_reason", ""), flush=True)
        bench_count = db.execute("SELECT count(*) FROM bench_history").fetchone()[0]
    assert bench_count == sum(x["complete"] for x in results)
    summary = {"native_attempts": len(results), "completed": bench_count, "unknown": len(results) - bench_count,
               "sqlite_bench_rows": bench_count, "equity_rows": sum(x.get("equity_rows", 0) for x in results),
               "fills_checked": sum(x.get("fill_count", 0) for x in results),
               "target_cells_checked": sum(x.get("target_cells_checked", 0) for x in results),
               "max_nav_error": max(x.get("max_nav_error", 0) for x in results),
               "max_cash_error": max(x.get("max_cash_error", 0) for x in results),
               "accounts": results, "orders_submitted": 0, "services_changed": 0, "independent_oos": False}
    save(out / "verification.json", summary)
    save(HERE / "results.json", summary)


if __name__ == "__main__":
    main()
