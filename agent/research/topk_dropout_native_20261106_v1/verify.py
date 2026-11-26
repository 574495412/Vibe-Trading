"""Check target selection against recorded fills and reconcile native account artifacts."""

import argparse
from collections import defaultdict
import importlib.util
import json
import math
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from run_native import HERE, PRIOR, REPLACEMENT_LIMITS, read, save, sha
from holx_repair import repair_holx


def expected_targets(out, row, momentum, dates):
    run = Path(row["run_dir"])
    artifacts = run / "artifacts"
    fills = defaultdict(list)
    for line in (artifacts / "fills.jsonl").read_text().splitlines():
        fill = json.loads(line)
        fills[fill["timestamp"][:10]].append(fill)
    actions = defaultdict(list)
    for action in read(artifacts / "corporate_action_journal.json"):
        actions[action["processed_session"]].append(action)

    signal_date = dict(zip(dates, momentum.index, strict=True))
    max_replacements = REPLACEMENT_LIMITS[row["mode"]]
    positions = defaultdict(float)
    checks = {}
    swaps = []
    forced_exits = 0
    for day in pd.read_csv(artifacts / "equity.csv").timestamp.str[:10]:
        for action in actions[day]:
            symbol = action["symbol"]
            qty = positions[symbol]
            assert math.isclose(qty, action["held_size"], abs_tol=1e-7)
            if action["kind"] == "split":
                positions[symbol] = qty * action["ratio"] - action.get("fractional_size", 0)
            if action["kind"] == "merger":
                positions[symbol] = 0
            if action.get("child"):
                positions[action["child"]] += qty * action["ratio"]
        for fill in fills[day]:
            if fill["reason"] == "modeled_delivered_share_sale":
                positions[fill["symbol"]] += fill["signed_quantity"]
        if day in signal_date:
            scores = momentum.loc[signal_date[day]].dropna()
            ordered = sorted(scores.index, key=lambda symbol: (-scores[symbol], symbol))
            rank = {symbol: i for i, symbol in enumerate(ordered)}
            held = {symbol for symbol, qty in positions.items() if qty > 1e-8}
            incumbents = sorted(held & rank.keys(), key=rank.__getitem__)[:10]
            assert len(ordered) >= 10
            selected = set(incumbents)
            for symbol in ordered:
                if symbol in selected:
                    continue
                if len(selected) < 10:
                    selected.add(symbol)
                    continue
                worst = max(selected, key=rank.__getitem__)
                if rank[symbol] >= rank[worst] or len(set(incumbents) - selected) >= max_replacements:
                    break
                selected.remove(worst)
                selected.add(symbol)
            exits = len(set(incumbents) - selected)
            assert exits <= max_replacements
            if row["mode"] == "top10":
                assert selected == set(ordered[:10])
            swaps.append(exits)
            forced_exits += len(held - rank.keys())
            checks[str(signal_date[day].date())] = {
                "execution_session": day,
                "allocations": {row["name"]: {"weights": {s[:-3]: 0.1 for s in sorted(selected)}}},
            }
        for fill in fills[day]:
            if fill["reason"] != "modeled_delivered_share_sale":
                positions[fill["symbol"]] += fill["signed_quantity"]

    assert len(checks) == len(signal_date)
    (out / "inputs").mkdir(exist_ok=True)
    save(out / "inputs/decisions.json", checks)
    return {
        "elective_replacements": sum(swaps),
        "max_elective_replacements": max(swaps),
        "forced_ineligible_positions": forced_exits,
        "monthly_sessions": len(swaps),
    }


def fill_metrics(run):
    artifacts = run / "artifacts"
    fills = [json.loads(line) for line in (artifacts / "fills.jsonl").read_text().splitlines()]
    prices = {}
    slip = 0.0
    gross = 0.0
    cfg = read(run / "config.json")
    for fill in fills:
        symbol = fill["symbol"]
        if symbol not in prices:
            prices[symbol] = pd.read_csv(artifacts / f"ohlcv_{symbol}.csv", index_col=0)
        day = fill["timestamp"][:10]
        qty = fill["signed_quantity"]
        terminal = fill["reason"] == "end_of_backtest"
        if not terminal and fill["reason"] != "modeled_delivered_share_sale":
            assert day in cfg["rebalance_mask"] and abs(qty - round(qty)) < 1e-8
        price = float(prices[symbol].loc[day, "close" if terminal else "open"])
        expected = price * (1 + math.copysign(cfg["slippage_us"], qty))
        assert math.isclose(fill["execution_price"], expected, rel_tol=0, abs_tol=1e-7)
        gross += fill["notional"]
        slip += qty * (fill["execution_price"] - price)
    metrics = pd.read_csv(artifacts / "metrics.csv").iloc[0]
    return {
        "two_sided_notional": gross,
        "model_fill_slippage": slip,
        "native_total_turnover": float(metrics.total_turnover),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", default="main_v2")
    out = HERE / "runtime" / parser.parse_args().batch
    accounts = read(out / "accounts.json")
    protocol = read(out / "protocol.json")
    expected = 4 * len(protocol.get("replacement_limits", ["top10", "drop1"]))
    if len(accounts) != expected:
        raise ValueError(f"Expected {expected} completed run attempts, found {len(accounts)}")
    prepared = read(out / "prepared.json")
    for path, digest in (prepared["factor_inputs"] | prepared["bridge_inputs"]).items():
        assert sha(Path(path)) == digest, path
    prior = PRIOR / "inputs/US/factors/MOM.csv"
    momentum = pd.read_csv(prior, index_col=0, parse_dates=True)
    scores = {}
    candidate_path = out / "candidate_inputs.json"
    if candidate_path.exists():
        for mode, candidate in read(candidate_path).items():
            score_file = Path(candidate["score_file"])
            assert sha(score_file) == candidate["score_sha256"]
            for path, digest in (candidate["bridge_inputs"] | candidate.get("extra_input_hashes", {})).items():
                assert sha(Path(path)) == digest, path
            scores[mode] = pd.read_csv(score_file, index_col=0, parse_dates=True)
    helper = HERE.parent / "conservative_native_20261106_v1/reconcile_recorded_account.py"
    spec = importlib.util.spec_from_file_location("reconcile_recorded_account", helper)
    reconciliation = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reconciliation)
    reconciliation.HERE = out
    results = []
    for row in accounts:
        run = Path(row["run_dir"])
        cfg = read(run / "config.json")
        original = read(Path(row["prior_run_dir"]) / "config.json")
        if protocol.get("holx_event_repair"):
            original = repair_holx(original, include_ea=protocol.get("ea_event_repair", False))
        assert cfg == {**original, "artifact_id": row["artifact_id"]}
        target_stats = {}
        if row["status"] == "ok":
            target_stats = expected_targets(out, row, scores.get(row["mode"], momentum), cfg["rebalance_mask"])
        checked = reconciliation.verify_account(row)
        if checked["complete"]:
            (out / "inputs/decisions.json").replace(run / "verified_decisions.json")
            path = run / "artifacts/equity.csv"
            equity = pd.read_csv(path).equity.to_numpy()
            values = np.r_[cfg["initial_cash"], equity]
            dd = np.min(values / np.maximum.accumulate(values) - 1)
            assert math.isclose(dd, checked["max_drawdown"], abs_tol=2e-6)
            assert row["bench"]["status"] == "recorded"
            checked.update(target_stats | fill_metrics(run))
            if row["mode"] == "top10":
                old = Path(row["prior_run_dir"]) / "artifacts"
                np.testing.assert_allclose(equity, pd.read_csv(old / "equity.csv").equity, rtol=0, atol=1e-7)
                assert (run / "artifacts/fills.jsonl").read_bytes() == (old / "fills.jsonl").read_bytes()
                checked["prior_control_identical"] = True
        results.append(checked)
        print(
            row["key"], checked["complete"], checked.get("calendar_cagr"), checked.get("failure_reason", ""), flush=True
        )

    with sqlite3.connect((out / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
        rows = db.execute(
            "select artifact_id, run_dir, annual_return, max_drawdown, sharpe from bench_history"
        ).fetchall()
    by_id = {row["artifact_id"]: row for row in results if row["complete"]}
    assert len(rows) == len(by_id) == len({row[0] for row in rows})
    for aid, run_dir, annual, dd, sharpe in rows:
        row = by_id[aid]
        assert run_dir == row["run_dir"]
        for measured, key in [(annual, "native_annual_return"), (dd, "max_drawdown"), (sharpe, "sharpe")]:
            assert math.isclose(measured, row[key], abs_tol=2e-6), (aid, key)

    pairs = []
    for top10 in (r for r in results if r["mode"] == "top10"):
        drop1 = next(
            r for r in results if r["mode"] == "drop1" and (r["cost"], r["claim"]) == (top10["cost"], top10["claim"])
        )
        pair = {"cost": top10["cost"], "claim": top10["claim"], "complete": top10["complete"] and drop1["complete"]}
        if pair["complete"]:
            for metric in (
                "total_return",
                "calendar_cagr",
                "max_drawdown",
                "fees",
                "two_sided_notional",
                "model_fill_slippage",
            ):
                pair[metric + "_delta"] = drop1[metric] - top10[metric]
        pairs.append(pair)
    cost_path = None
    drop_standard = next((r for r in results if r["key"] == "drop1_standard_gross"), None)
    drop_stress = next((r for r in results if r["key"] == "drop1_stress_gross"), None)
    if drop_standard and drop_stress and drop_standard["complete"] and drop_stress["complete"]:
        standard_dir = Path(drop_standard["run_dir"])
        stress_dir = Path(drop_stress["run_dir"])
        positions, targets = [
            (
                pd.read_csv(standard_dir / "artifacts" / filename, index_col=0).gt(1e-8)
                != pd.read_csv(stress_dir / "artifacts" / filename, index_col=0).gt(1e-8)
            ).any(axis=1)
            for filename in ("positions.csv", "target_positions.csv")
        ]
        dates = read(standard_dir / "config.json")["rebalance_mask"]
        cost_path = {
            "different_actual_basket_sessions": int(positions.sum()),
            "total_sessions": len(positions),
            "different_target_basket_rebalances": int(targets.loc[dates].sum()),
            "total_rebalances": len(dates),
        }
    save(
        out / "results.json",
        {
            "batch": str(out),
            "bench_rows": len(rows),
            "native_runs": len(results),
            "reconciler_sha256": sha(helper),
            "factor_result": read(out / "factor_result.json"),
            "accounts": results,
            "pairs": pairs,
            "drop1_gross_cost_path_comparison": cost_path,
        },
    )


if __name__ == "__main__":
    main()
