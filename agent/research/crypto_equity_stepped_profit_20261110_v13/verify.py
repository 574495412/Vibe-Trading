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


def audit_retry(row, run, cfg, journal, protocol):
    if row["retry_mode"] == "off":
        assert cfg["cash_rebalance_retry_sessions"] == 0 and not journal
        return {"mode": "off", "retry_fills": 0}
    assert cfg["cash_rebalance_retry_sessions"] == 5
    fills = [json.loads(line) for line in (run / "artifacts/fills.jsonl").read_text().splitlines()]
    dates = pd.read_csv(run / "artifacts/equity.csv", index_col=0, parse_dates=True).index
    targets = pd.read_csv(run / "artifacts/target_positions.csv", index_col=0, parse_dates=True)
    state, ids, retry_indices = {}, set(), set()
    born_count = attempt_count = 0
    reasons = defaultdict(int)
    for event in journal:
        day = event["date"]
        bar = dates.get_loc(pd.Timestamp(day))
        if event["event"] == "enqueue":
            assert day in cfg["rebalance_mask"] and bar < len(dates) - 1
            assert event["id"] not in ids and event["symbol"] not in state
            assert event["born_bar"] == bar and event["expires_bar"] == bar + 5
            assert event["remaining"] == event["initial_unfilled"] > 0
            assert event["locked_sale_proceeds"] > 0
            assert abs(event["target_weight"] - targets.loc[day, event["symbol"]]) < 1e-12
            assert abs(event["budget"] - targets.loc[day].clip(lower=0).sum()) < 1e-12
            assert any(f["signed_quantity"] < 0 and f["timestamp"][:10] <= day for f in fills)
            ids.add(event["id"])
            state[event["symbol"]] = dict(event)
            born_count += 1
        elif event["event"] == "attempt":
            assert day not in cfg["rebalance_mask"] and bar < len(dates) - 1 and event["bar"] == bar
            attempt_count += 1
            actual = fills[event["first_fill_index"] : event["first_fill_index"] + event["fill_count"]]
            assert len(actual) == len(event["filled"])
            filled_qty = defaultdict(float)
            for offset, (fill, claimed) in enumerate(zip(actual, event["filled"], strict=True)):
                idx = event["first_fill_index"] + offset
                assert idx not in retry_indices
                retry_indices.add(idx)
                assert fill["timestamp"][:10] == day and fill["signed_quantity"] > 0
                assert fill["symbol"] == claimed["symbol"] and fill["signed_quantity"] == claimed["quantity"]
                assert (
                    abs(fill["execution_price"] - claimed["price"]) < 1e-8 and abs(fill["fee"] - claimed["fee"]) < 1e-8
                )
                assert fill["symbol"] in state
                filled_qty[fill["symbol"]] += fill["signed_quantity"]
            notional = sum(f["quantity"] * f["price"] for f in event["filled"])
            spent = notional + sum(f["fee"] for f in event["filled"])
            assert spent <= event["available_before"] + 1e-7
            assert notional <= event["buy_notional_room"] + 1e-7
            assert (
                event["gross_before"] + notional <= event["pre_fee_budget"] * event["open_equity_before"] + 1e-7
                or notional == 0
            )
            assert {i["symbol"] for i in event["intents"]} == set(state)
            for intent in event["intents"]:
                previous = state[intent["symbol"]]
                assert previous["id"] == intent["id"] and previous["born_bar"] < bar <= previous["expires_bar"]
                assert intent["initial_unfilled"] == previous["initial_unfilled"]
                assert abs(previous["remaining"] - filled_qty[intent["symbol"]] - intent["remaining"]) < 1e-7
                assert -1e-7 <= intent["remaining"] <= intent["initial_unfilled"]
                state[intent["symbol"]].update(intent)
        elif event["event"] == "cancel":
            original = state.pop(event["symbol"])
            assert original["id"] == event["id"] and abs(original["remaining"] - event["remaining"]) < 1e-7
            reason = event["reason"]
            reasons[reason] += 1
            if reason == "completed":
                assert original["remaining"] <= 1e-8
            elif reason == "expired":
                assert bar > original["expires_bar"]
            elif reason == "new_scheduled_target":
                assert day in cfg["rebalance_mask"]
            elif reason == "terminal":
                assert bar == len(dates) - 1
            elif reason == "corporate_action":
                prefix = row["market"].lower()
                assert any(
                    e["symbol"] == event["symbol"]
                    and e["kind"] != "dividend"
                    and original["born_date"] < e["date"] <= day
                    for e in cfg[prefix + "_corporate_actions"]
                )
            else:
                assert reason in {"stopped", "profit_guard"}
        else:
            raise AssertionError(event)
    assert not state
    return {
        "mode": "settlement",
        "enqueued_intents": born_count,
        "attempts": attempt_count,
        "retry_fills": len(retry_indices),
        "cancellations": dict(reasons),
        "all_original_quantity_caps_checked": True,
    }


def audit(row, db, protocol):
    run = Path(row["run_dir"])
    cfg = read(run / "config.json")
    provenance = read(run / "research_provenance.json")
    for name, key in [
        ("config.json", "config_sha256"),
        ("code/signal_engine.py", "signal_sha256"),
        ("data_bridge.yaml", "bridge_sha256"),
    ]:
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
        return {
            **row,
            "complete": False,
            "return_evidence": "UNKNOWN",
            "failure_reason": errors[-1] if errors else text[-1000:],
        }
    assert state == "success"
    assert receipt["bench_record"]["status"] == "recorded"
    assert len(benches) == 1 and benches[0]["run_dir"] == str(run) and benches[0]["bench_type"] == "initial"
    artifacts = run / "artifacts"
    rules = protocol["windows"][row["market"]][row["window"]]
    equity = pd.read_csv(artifacts / "equity.csv", index_col=0, parse_dates=True)
    metric = pd.read_csv(artifacts / "metrics.csv").iloc[0]
    targets = pd.read_csv(artifacts / "target_positions.csv", index_col=0, parse_dates=True)
    actual_positions = pd.read_csv(artifacts / "positions.csv", index_col=0, parse_dates=True)
    flat_target = actual_positions.abs().sum(axis=1).lt(1e-12) & targets.abs().sum(axis=1).gt(0)
    flat_target.iloc[-1] = False
    assert str(equity.index[0].date()) == rules["start"] and str(equity.index[-1].date()) == rules["end"]
    sources = yaml.safe_load((run / "data_bridge.yaml").read_text())["sources"]
    data = {s["symbol"]: pd.read_csv(s["path"], index_col=0, parse_dates=True) for s in sources}
    from target_audit import audit_targets

    target_error = audit_targets(row, run, cfg, data, targets)
    retry_file = artifacts / "cash_rebalance_retry.json"
    retry_journal = read(retry_file) if retry_file.exists() else []
    from guard_audit import audit_guard
    guard_stats = audit_guard(row, run, cfg, data)
    retry_stats = audit_retry(row, run, cfg, retry_journal, protocol)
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

    indexed_fills = {id(f): i for i, f in enumerate(fills)}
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
                    accrue(
                        action["fractional_size"] * action["modeled_fractional_price"]
                        - action["modeled_fractional_fee"],
                        due(day),
                    )
                    fees += action["modeled_fractional_fee"]
            else:
                if action["kind"] == "merger":
                    held[symbol] = 0
                if action.get("child"):
                    held[action["child"]] += quantity * float(action["ratio"])
                if float(action.get("amount", 0)):
                    dividends += accrue(quantity * float(action["amount"]), action.get("pay_date"))
        attempts = [r for r in retry_journal if r["event"] == "attempt" and r["date"] == day]
        enqueued = [r for r in retry_journal if r["event"] == "enqueue" and r["date"] == day]
        guard_fills = [f for f in by_day[day] if indexed_fills[id(f)] in guard_stats["risk_fill_indices"]]
        decision_held = dict(held)
        decision_cash = cash
        guard_locked = 0.0
        for f in guard_fills:
            decision_held[f["symbol"]] = decision_held.get(f["symbol"], 0.0) + f["signed_quantity"]
            value = f["signed_quantity"] * f["execution_price"]
            decision_cash -= value + f["fee"]
            guard_locked += -value - f["fee"]
        if enqueued:
            gross_open = sum(q * float(data[s].loc[ts, "open"]) for s, q in decision_held.items() if q > 1e-8)
            for intent in enqueued:
                symbol = intent["symbol"]
                price = float(data[symbol].loc[ts, "open"]) * (1 + cfg["slippage_" + prefix])
                lot = cfg["hk_lot_sizes"][symbol] if prefix == "hk" else 1
                desired = math.floor(intent["target_weight"] * (decision_cash + gross_open) / price / lot) * lot
                bought = sum(
                    f["signed_quantity"] for f in by_day[day] if f["symbol"] == symbol and f["signed_quantity"] > 0
                )
                assert abs(desired - decision_held.get(symbol, 0.0) - bought - intent["initial_unfilled"]) < 1e-6
        assert len(attempts) <= 1
        if attempts:
            attempt = attempts[0]
            gross_open = sum(q * float(data[s].loc[ts, "open"]) for s, q in decision_held.items() if q > 1e-8)
            assert abs(attempt["available_before"] - (decision_cash - locked(day) - guard_locked)) < 1e-6
            assert abs(attempt["gross_before"] - gross_open) < 1e-6
            assert abs(attempt["open_equity_before"] - decision_cash - gross_open) < 1e-6
            retry_target = {q["symbol"]: q for q in attempt["intents"]}
            for fill in attempt["filled"]:
                cap = retry_target[fill["symbol"]]["target_weight"] * attempt["open_equity_before"]
                assert (decision_held.get(fill["symbol"], 0.0) + fill["quantity"]) * fill["price"] <= cap + 1e-6
        used = defaultdict(float)
        for fill in by_day[day]:
            symbol, quantity = fill["symbol"], fill["signed_quantity"]
            terminal = fill["reason"] == "end_of_backtest"
            if not terminal:
                assert (
                    fill["reason"] == "modeled_delivered_share_sale"
                    or indexed_fills[id(fill)] in guard_stats["risk_fill_indices"]
                    or day in cfg["rebalance_mask"]
                    or any(j["event"] == "attempt" and j["date"] == day and j["fill_count"] > 0 for j in retry_journal)
                )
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
        marks = sum(
            quantity * float(data[symbol].loc[ts, "close"]) for symbol, quantity in held.items() if quantity > 1e-8
        )
        nav_error.append(abs(cash + marks - nav.equity))
        exposure.append(marks / nav.equity)
        if ts != equity.index[-1]:
            cash_error += [
                abs(cash - journals[day]["capital_including_claims"]),
                abs(cash - locked(day) - journals[day]["available_cash"]),
            ]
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
    assert abs(closed.commission.sum() - fees) < 1e-6, (
        "All allocated native fees must reconcile after complete liquidation"
    )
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
    return {
        **row,
        "complete": True,
        "retry_audit": retry_stats,
        "profit_guard_audit": guard_stats,
        "flat_sessions_with_positive_target": int(flat_target.sum()),
        "final_value": float(path[-1]),
        "absolute_profit": float(path[-1] - path[0]),
        "total_return": total,
        "calendar_cagr": float((1 + total) ** (365.25 / (equity.index[-1] - equity.index[0]).days) - 1),
        "max_drawdown": dd,
        "sharpe": sharpe,
        "native_win_rate": float(metric.win_rate),
        "net_win_rate": float(metric.net_win_rate),
        "net_profit_factor": pf,
        "net_profit_loss_ratio": wl,
        "net_closed_trade_pnl": float(net.sum()),
        "closed_slices": len(closed),
        "fees": fees,
        "modeled_slippage": slippage,
        "two_sided_notional": notional,
        "cash_dividends_and_claims_accrued": dividends,
        "average_exposure": float(np.mean(exposure)),
        "average_closed_slice_bars": float(metric.avg_holding_days),
        "calendar_year_segments": slices,
        "monthly_nav_win": {
            "selection_metric": True,
            "months": monthly_returns,
            "winning_months": sum(m["return"] > 0 for m in monthly_returns),
            "all_months": len(monthly_returns),
            "win_rate_including_zero_return_months": sum(m["return"] > 0 for m in monthly_returns)
            / len(monthly_returns),
        },
        "equity_rows": len(equity),
        "fill_count": len(fills),
        "target_cells": int(targets.size),
        "max_target_alignment_error": target_error,
        "max_nav_error": max(nav_error),
        "max_cash_error": max(cash_error, default=0),
        "independent_oos": False,
        "deployment_qualified": False,
    }


def audit_campaign(row, result):
    run = Path(row["run_dir"])
    report = read(run / "artifacts/campaigns.json")
    metrics = pd.read_csv(run / "artifacts/metrics.csv").iloc[0]
    for k, v in report["metrics"].items():
        assert pd.isna(metrics[k]) if v is None else abs(metrics[k] - v) < 1e-10, (row["key"], k)
    if not report["metrics"]["campaign_evidence_complete"]:
        return {"stats": report["metrics"], "diagnostics": report["diagnostics"], "independent_check": "UNKNOWN"}
    # The study is fully liquidated; native open evidence cannot be hidden.
    assert report["metrics"]["open_campaign_count"] == 0
    csv = pd.read_csv(run / "artifacts/trades.csv")
    assert len(csv) % 2 == 0
    groups = {}
    for i in range(0, len(csv), 2):
        entry, exit = csv.iloc[i], csv.iloc[i + 1]
        assert entry.event == "entry" and exit.event == "exit" and entry.code == exit.code
        key = entry.code, 1 if entry.side == "buy" else -1, str(pd.Timestamp(entry.timestamp))
        groups[key] = groups.get(key, 0.0) + exit.net_pnl
    native = {(x["symbol"], x["direction"], str(pd.Timestamp(x["entry_time"]))): x for x in report["campaigns"]}
    assert set(groups) == set(native) and len(groups) == report["metrics"]["closed_campaign_count"]
    fills = [json.loads(x) for x in (run / "artifacts/fills.jsonl").read_text().splitlines()]
    indices = []
    for key, pnl in groups.items():
        episode = native[key]
        assert episode["complete"] and abs(pnl - episode["net_realized_trading_pnl"]) < 1e-7
        fee = sum(fills[i]["fee"] for i in episode["fill_indices"])
        assert abs(fee - episode["allocated_commission"]) < 1e-7
        assert (
            fills[episode["fill_indices"][0]]["action"] == "open"
            and fills[episode["fill_indices"][-1]]["action"] == "close"
        )
        indices += episode["fill_indices"]
    assert sorted(indices) == list(range(len(fills)))
    values = list(groups.values())
    wr = sum(v > 0 for v in values) / len(values)
    assert abs(wr - report["metrics"]["net_campaign_win_rate"]) < 1e-12
    assert abs(sum(values) - metrics.net_closed_trade_pnl) < 1e-7
    return {
        "stats": report["metrics"],
        "diagnostics": report["diagnostics"],
        "independent_check": "PASS",
        "all_actual_fills_owned_once": True,
        "nontrade_cash_NAV_difference": result["absolute_profit"] - sum(values),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    p = read(HERE / "protocol.json")
    for f, d in {**p["source_hashes"], **p["input_hashes"], **p["protected_hashes"]}.items():
        assert sha(f) == d, f
    rows = read(out / "accounts.json")
    expected = {
        (m, w, method, c, v)
        for m in p["windows"]
        for w in p["windows"][m]
        for method in p["methods"]
        for c in p["costs"]
        for v in p["claim_cases"]
    }
    assert {(r["market"], r["window"], r["policy"], r["cost"], r["claim"]) for r in rows} == expected
    assert len(rows) == len(expected) == 32
    hypotheses = {h["hypothesis_id"]: h for h in read(out / "hypotheses.json")}
    results = []
    with sqlite3.connect((out / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in rows:
            result = audit(row, db, p)
            if result["complete"]:
                assert any(
                    card["backtest_run_dir"] == row["run_dir"] for card in hypotheses[row["hypothesis_id"]]["run_cards"]
                )
                result["campaign_audit"] = audit_campaign(row, result)
                if row["policy"] == "off":
                    assert row["financial_parity"] and all(read(Path(row["run_dir"]) / "parent_parity.json").values())
            results.append(result)
            save(out / "verification_partial.json", results)
            print(
                "VERIFIED",
                row["key"],
                result["complete"],
                result.get("campaign_audit", {}).get("independent_check"),
                flush=True,
            )
        count = db.execute("SELECT count(*) FROM bench_history").fetchone()[0]
        assert count == sum(x["complete"] for x in results)
    summary = {
        "accounts": results,
        "attempts": len(rows),
        "actual_benches": count,
        "unknown": len(rows) - count,
        "campaign_unavailable": sum(x.get("campaign_audit", {}).get("independent_check") != "PASS" for x in results),
        "equity_rows_checked": sum(x.get("equity_rows", 0) for x in results),
        "fills_checked": sum(x.get("fill_count", 0) for x in results),
        "target_cells_checked": sum(x.get("target_cells", 0) for x in results),
        "independent_oos": False,
        "orders": 0,
        "services_changed": 0,
        "verification_source_sha256": sha(Path(__file__)),
    }
    save(HERE / "results.json", summary)
    pd.DataFrame(
        [
            {k: v for k, v in r.items() if not isinstance(v, (dict, list))}
            | r.get("campaign_audit", {}).get("stats", {})
            for r in results
        ]
    ).to_csv(HERE / "account_summary.csv", index=False)


if __name__ == "__main__":
    main()
