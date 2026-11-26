"""Reconcile observed native fills/cash/NAV, timing, fee statistics and SQLite.

This verifier never generates hypothetical trades or a replacement backtest.
Target alignment uses the sealed pre-run signal outputs; causal correctness is
separately checked by future perturbation/truncation tests.
"""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
import yaml

from common import HERE, read, save, sha


def audit(row, db, protocol):
    run = Path(row["run_dir"])
    cfg = read(run / "config.json")
    provenance = read(run / "research_provenance.json")
    for name, key in [("config.json", "config_sha256"), ("code/signal_engine.py", "signal_sha256"), ("data_bridge.yaml", "bridge_sha256")]:
        assert sha(run / name) == provenance[key], name
    for path, digest in provenance["input_hashes"].items():
        assert sha(path) == digest, path
    benches = db.execute("SELECT * FROM bench_history WHERE artifact_id=?", (row["artifact_id"],)).fetchall()
    receipt = read(run / "backtest_tool_receipt.json")
    state = read(run / "state.json")["status"]
    if row["status"] != "ok":
        assert state in {"failed", "failure"} and not benches
        assert receipt["bench_record"]["status"] == "skipped"
        text = receipt.get("stdout", "") + receipt.get("stderr", "")
        errors = [line for line in text.splitlines() if line.startswith(("ValueError:", "RuntimeError:"))]
        return {**row, "complete": False, "return_evidence": "UNKNOWN", "failure_reason": errors[-1] if errors else text[-1000:]}
    assert state == "success"
    assert receipt["bench_record"]["status"] == "recorded"
    assert len(benches) == 1 and benches[0]["run_dir"] == str(run) and benches[0]["bench_type"] == "initial"
    artifacts = run / "artifacts"
    rules = {**protocol["markets"][row["market"]], **protocol["windows"][row["window"]]}
    equity = pd.read_csv(artifacts / "equity.csv", index_col=0, parse_dates=True)
    metric = pd.read_csv(artifacts / "metrics.csv").iloc[0]
    targets = pd.read_csv(artifacts / "target_positions.csv", index_col=0, parse_dates=True)
    assert str(equity.index[0].date()) == rules["start"] and str(equity.index[-1].date()) == rules["end"]
    inputs = run.parents[1] / "policy_inputs" / (row["market"] + "_" + row["window"] + "_" + row["policy"])
    expected = pd.read_csv(inputs / "expected_unshifted_targets.csv", index_col=0, parse_dates=True).shift(1).fillna(0).loc[targets.index, targets.columns]
    target_error = float((targets - expected).abs().to_numpy().max())
    assert target_error < 1e-12
    sources = yaml.safe_load((run / "data_bridge.yaml").read_text())["sources"]
    data = {s["symbol"]: pd.read_csv(s["path"], index_col=0, parse_dates=True) for s in sources}
    fills = [json.loads(line) for line in (artifacts / "fills.jsonl").read_text().splitlines()]
    by_day = defaultdict(list)
    for fill in fills:
        by_day[fill["timestamp"][:10]].append(fill)
    actions = defaultdict(list)
    for action in read(artifacts / "corporate_action_journal.json"):
        actions[action["processed_session"]].append(action)
    journals = {r["date"]: r for r in read(artifacts / "cash_account_journal.json")}
    prefix = row["market"].lower()
    settlement = pd.to_datetime(cfg[prefix + "_settlement_dates"])
    held = defaultdict(float)
    cash = float(cfg["initial_cash"])
    claims = []
    nav_error, cash_error, exposure = [], [], []
    fees = slippage = notional = 0.0
    dividends = 0.0

    def due(day):
        lag = 2 if prefix == "hk" or day < "2024-05-28" else 1
        return str(settlement[settlement > pd.Timestamp(day)][lag - 1].date())

    def locked(day):
        return sum(amount for pay, amount in claims if pay is None or day <= pay)

    def accrue(amount, pay):
        nonlocal cash
        if pay is None and row["claim"] == "zero":
            amount = 0.0
        cash += amount
        claims.append((pay, amount))
        return amount

    for ts, nav in equity.iterrows():
        day = str(ts.date())
        for action in actions[day]:
            symbol = action["symbol"]
            quantity = held[symbol]
            assert abs(quantity - action["held_size"]) < 1e-7
            if action["kind"] == "dividend":
                dividends += accrue(quantity * float(action["amount"]), action.get("pay_date"))
            elif action["kind"] == "split":
                held[symbol] *= float(action["ratio"])
                if action.get("fractional_size"):
                    held[symbol] -= action["fractional_size"]
                    accrue(action["fractional_size"] * action["modeled_fractional_price"] - action["modeled_fractional_fee"], due(day))
                    fees += action["modeled_fractional_fee"]
            else:
                raise AssertionError("Unexpected action in this small frozen pool: " + str(action))
        used = defaultdict(float)
        for fill in by_day[day]:
            symbol, quantity = fill["symbol"], fill["signed_quantity"]
            terminal = fill["reason"] == "end_of_backtest"
            if not terminal:
                assert day in cfg["rebalance_mask"]
                lot = cfg["hk_lot_sizes"][symbol] if prefix == "hk" else 1
                assert abs(quantity / lot - round(quantity / lot)) < 1e-8
            price = float(data[symbol].loc[ts, "close" if terminal else "open"])
            adjusted = price * (1 + math.copysign(cfg["slippage_" + prefix], quantity))
            assert abs(adjusted - fill["execution_price"]) < 1e-7
            value = quantity * adjusted
            rate = cfg["hk_all_in_fee_bps"] / 10000 if prefix == "hk" else cfg["us_commission"]
            minimum = cfg["hk_minimum_fee"] if prefix == "hk" else cfg["us_minimum_fee"]
            fee = max(abs(value) * rate, minimum)
            assert abs(fee - fill["fee"]) < 1e-6
            assert abs(abs(value) - fill["notional"]) < 1e-6
            previous = data[symbol].index[data[symbol].index.get_loc(ts) - 1]
            capacity = float(data[symbol].loc[previous, "volume"]) * cfg["equity_max_previous_volume_fraction"]
            used[symbol] += abs(quantity)
            assert used[symbol] <= capacity + 1e-8 and data[symbol].loc[ts, "volume"] > 0
            if quantity > 0:
                assert cash - locked(day) + 1e-6 >= value + fee
            else:
                claims.append((due(day), -value - fee))
            cash -= value + fee
            held[symbol] += quantity
            assert held[symbol] > -1e-7
            fees += fee
            slippage += abs(quantity) * abs(adjusted - price)
            notional += abs(value)
        marks = sum(quantity * float(data[symbol].loc[ts, "close"]) for symbol, quantity in held.items() if quantity > 1e-8)
        nav_error.append(abs(cash + marks - nav.equity))
        exposure.append(marks / nav.equity)
        if ts != equity.index[-1]:
            cash_error += [abs(cash - journals[day]["capital_including_claims"]),
                           abs(cash - locked(day) - journals[day]["available_cash"])]
    assert max(nav_error) < 1e-5 and max(cash_error, default=0) < 1e-5
    assert all(abs(q) < 1e-7 for q in held.values())
    path = np.r_[cfg["initial_cash"], equity.equity.to_numpy()]
    returns = path[1:] / path[:-1] - 1
    total = float(path[-1] / path[0] - 1)
    dd = float((path / np.maximum.accumulate(path) - 1).min())
    sharpe = float(returns.mean() / (returns.std(ddof=1) + 1e-10) * np.sqrt(252))
    annual = float((1 + total) ** (252 / len(equity)) - 1)
    for name, value in {"total_return": total, "max_drawdown": dd, "annual_return": annual, "sharpe": sharpe}.items():
        assert abs(value - metric[name]) < 2e-6, (row["key"], name)
        if name in benches[0].keys():
            assert abs(benches[0][name] - value) < 2e-6
    trades = pd.read_csv(artifacts / "trades.csv")
    closed = trades.loc[trades.event.eq("exit")]
    net = closed.net_pnl.to_numpy()
    assert len(closed) == int(metric.trade_count)
    assert np.allclose(closed.pnl - closed.commission, closed.net_pnl, atol=0.000051)
    assert abs(net.sum() - metric.net_closed_trade_pnl) < 1e-7
    assert abs(float((net > 0).mean()) - metric.net_win_rate) < 1e-10
    wins, losses = net[net > 0], net[net < 0]
    pf = float(wins.sum() / -losses.sum()) if len(losses) else None
    wl = float(wins.mean() / -losses.mean()) if len(losses) and len(wins) else (0.0 if len(losses) else None)
    for name, value in [("net_profit_factor", pf), ("net_profit_loss_ratio", wl)]:
        assert pd.isna(metric[name]) if value is None else abs(metric[name] - round(value, 4)) < 1e-9
    assert abs(closed.commission.sum() - fees) < 1e-6, "All allocated native fees must reconcile after complete liquidation"
    slices = []
    for year, group in equity.groupby(equity.index.year):
        prior = equity.loc[equity.index < group.index[0]]
        seed = float(prior.equity.iloc[-1]) if len(prior) else cfg["initial_cash"]
        slices.append({"year": int(year), "return": float(group.equity.iloc[-1] / seed - 1), "sessions": len(group)})
    monthly_returns = []
    for month, group in equity.groupby(equity.index.to_period("M")):
        prior = equity.loc[equity.index < group.index[0]]
        seed = float(prior.equity.iloc[-1]) if len(prior) else cfg["initial_cash"]
        monthly_returns.append({"month": str(month), "return": float(group.equity.iloc[-1] / seed - 1)})
    return {**row, "complete": True, "final_value": float(path[-1]), "absolute_profit": float(path[-1] - path[0]),
        "total_return": total, "calendar_cagr": float((1 + total) ** (365.25 / (equity.index[-1] - equity.index[0]).days) - 1),
        "max_drawdown": dd, "sharpe": sharpe, "native_win_rate": float(metric.win_rate), "net_win_rate": float(metric.net_win_rate),
        "net_profit_factor": pf, "net_profit_loss_ratio": wl, "net_closed_trade_pnl": float(net.sum()),
        "closed_slices": len(closed), "fees": fees, "modeled_slippage": slippage, "two_sided_notional": notional,
        "cash_dividends_and_claims_accrued": dividends, "average_exposure": float(np.mean(exposure)),
        "average_closed_slice_bars": float(metric.avg_holding_days), "calendar_year_segments": slices,
        "monthly_nav_win": {"selection_metric": True, "months": monthly_returns,
            "winning_months": sum(m["return"] > 0 for m in monthly_returns), "all_months": len(monthly_returns),
            "win_rate_including_zero_return_months": sum(m["return"] > 0 for m in monthly_returns) / len(monthly_returns)},
        "equity_rows": len(equity), "fill_count": len(fills), "target_cells": int(targets.size),
        "max_target_alignment_error": target_error, "max_nav_error": max(nav_error), "max_cash_error": max(cash_error, default=0),
        "independent_oos": False, "deployment_qualified": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    protocol = read(out / "protocol.json")
    prep = read(HERE / "runtime/inputs_v2/prepared.json")
    assert sha(HERE / "protocol_v2.json") == prep["protocol_sha256"]
    for path, digest in {**prep["input_hashes"], **protocol["source_hashes"], **protocol["protected_hashes"]}.items():
        assert sha(path) == digest, path
    rows = read(out / "accounts.json")
    expected = {(m, w, p, c, v) for m in protocol["markets"] for w in protocol["windows"] for p in protocol["policies"] for c in protocol["costs"] for v in protocol["claim_cases"]}
    assert {(r["market"], r["window"], r["policy"], r["cost"], r["claim"]) for r in rows} == expected
    assert len(rows) == len(expected) == protocol["expected_accounts"]
    results = []
    hypotheses = {h["hypothesis_id"]: h for h in read(out / "hypotheses.json")}
    with sqlite3.connect((out / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in rows:
            result = audit(row, db, protocol)
            if result["complete"]:
                assert any(card["backtest_run_dir"] == row["run_dir"] for card in hypotheses[row["hypothesis_id"]]["run_cards"])
            results.append(result)
            save(out / "verification_partial.json", results)
            print("VERIFIED", row["key"], result["complete"], flush=True)
        bench_count = db.execute("SELECT count(*) FROM bench_history").fetchone()[0]
        assert bench_count == sum(r["complete"] for r in results)
    summary = {"accounts": results, "attempts": len(rows), "actual_benches": bench_count, "unknown": len(rows) - bench_count,
        "equity_rows_checked": sum(r.get("equity_rows", 0) for r in results), "fills_checked": sum(r.get("fill_count", 0) for r in results),
        "target_cells_checked": sum(r.get("target_cells", 0) for r in results), "verification_source_sha256": sha(Path(__file__)),
        "protected_hashes_unchanged": True, "independent_oos": False, "services_changed": 0, "orders": 0}
    save(HERE / "results.json", summary)
    save(out / "verification.json", summary)
    pd.DataFrame([{k: v for k, v in r.items() if not isinstance(v, (dict, list))} for r in results]).to_csv(HERE / "account_summary.csv", index=False)


if __name__ == "__main__":
    main()
