"""Reconcile real native accounts, independent scalar targets, actual SQLite benches."""

import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import math
import statistics
import numpy as np
import pandas as pd
from freeze import HERE, ROOT, R, read, save, sha


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def expected(candidate, inputs, calendar):
    if candidate["mode"] == "FIXED":
        return {s: pd.Series(candidate["weights"].get(s, 0.0), index=f.index) for s, f in inputs.items()}
    symbols = sorted(inputs)
    idx = inputs[symbols[0]].index
    out = {s: [] for s in symbols}
    n = candidate["n"]
    budget = candidate["budget"]
    for i, day in enumerate(idx):
        if candidate["mode"] == "INCUMBENT_HK":
            scores = {}
            if i >= 252:
                for s in symbols:
                    xs = inputs[s].total_return.iloc[i - 252 : i + 1].tolist()
                    ret = [b / a - 1 for a, b in zip(xs, xs[1:])]
                    scores[s] = (xs[-22] / xs[0] - 1) / statistics.stdev(ret[-63:])
        else:
            pool = [
                s
                for s in symbols
                if inputs[s].loc[day, "eligible"] == 1
                and all(np.isfinite(inputs[s].loc[day, "score_" + k]) for k in ["HIGH", "MOM"])
            ]
            vals = {k: {s: float(inputs[s].loc[day, "score_" + k]) for s in pool} for k in ["HIGH", "MOM"]}
            if candidate["name"] == "COMBO":

                def rank(v, s):
                    return (sum(x < v[s] for x in v.values()) + (sum(x == v[s] for x in v.values()) + 1) / 2) / len(v)

                scores = {s: (rank(vals["HIGH"], s) + rank(vals["MOM"], s)) / 2 for s in pool}
            else:
                scores = vals[candidate["name"]]
        chosen = sorted(scores, key=lambda s: (-scores[s], s))[:n] if len(scores) >= n else []
        for s in symbols:
            out[s].append(budget / n if s in chosen else 0.0)
    return {s: pd.Series(v, index=idx) for s, v in out.items()}


def main():
    us = module("us_reconciliation", R / "conservative_native_20261106_v1/reconcile_recorded_account.py")
    us.HERE = HERE
    sys.path.insert(0, str(R / "source_strategy_rd_20261106_v1"))
    hk = module("hk_reconciliation", R / "source_strategy_rd_20261106_v1/verify_native.py")
    hk.HERE = HERE
    hk.ROOT = ROOT
    hk.expected_targets = expected
    rows = read(HERE / "runtime/main_v2/accounts.json")
    prep = read(HERE / "prepared.json")
    p = read(HERE / "protocol.json")
    results = []
    for row in rows:
        run = Path(row["run_dir"])
        prov = read(run / "research_provenance.json")
        for f, d in prov["inputs"].items():
            assert sha(f) == d
        checked = us.verify_account(row) if row["market"] == "US" else hk.verify_account(row, prep)
        if checked["complete"]:
            cfg = read(run / "config.json")
            eq = pd.read_csv(run / "artifacts/equity.csv", index_col=0, parse_dates=True).equity
            values = np.r_[cfg["initial_cash"], eq.to_numpy()]
            dd = float((values / np.maximum.accumulate(values) - 1).min())
            assert abs(dd - checked["max_drawdown"]) < 2e-6
            cagr = float((eq.iloc[-1] / cfg["initial_cash"]) ** (365.25 / (eq.index[-1] - eq.index[0]).days) - 1)
            checked["calendar_cagr"] = cagr
            # Readback metric values checked directly, including US old helper
            bench = read(run / "bench_readback.json")[0]
            for k in ["annual_return", "max_drawdown", "sharpe"]:
                expected_metric = checked["native_annual_return"] if k == "annual_return" else checked[k]
                assert abs(bench[k] - expected_metric) < 2e-6, (row["key"], k)
            if row["market"] == "US":
                # Independent daily fill assertions supplement journal reconciliation.
                prices = {
                    s: pd.read_csv(run / "artifacts" / ("ohlcv_" + s + ".csv"), index_col=0, parse_dates=True)
                    for s in cfg["codes"]
                }
                fills = [json.loads(line) for line in (run / "artifacts/fills.jsonl").read_text().splitlines()]
                for f in fills:
                    s = f["symbol"]
                    q = f["signed_quantity"]
                    day = pd.Timestamp(f["timestamp"][:10])
                    terminal = f["reason"] == "end_of_backtest"
                    action = f["reason"] == "modeled_delivered_share_sale"
                    if not terminal and not action:
                        assert str(day.date()) in cfg["rebalance_mask"] and abs(q - round(q)) < 1e-8
                    raw = float(prices[s].loc[day, "close" if terminal else "open"])
                    price = raw * (1 + math.copysign(cfg["slippage_us"], q))
                    assert abs(price - f["execution_price"]) < 1e-7
                checked["fill_price_lot_clock_checks"] = len(fills)
            checked["dd_pass"] = dd >= -0.35
        results.append(checked)
        save(HERE / "verification_partial.json", {"accounts": results, "in_progress": len(results) != len(rows)})
        print(
            row["key"],
            checked["complete"],
            checked.get("calendar_cagr"),
            checked.get("failure_reason", checked.get("reason", "")),
            flush=True,
        )
    lookup = {(x["market"], x["name"], x["cost"], x["claim"]): x for x in results}
    for x in results:
        if not x["complete"]:
            continue
        controls = ["INCUMBENT", "QQQ" if x["market"] == "US" else "2800"]
        x["cagr_differences"] = {
            k: x["calendar_cagr"] - lookup[(x["market"], k, x["cost"], x["claim"])]["calendar_cagr"]
            for k in controls
            if lookup[(x["market"], k, x["cost"], x["claim"])]["complete"]
        }
        x["historical_threshold_pass"] = (
            len(x["cagr_differences"]) == 2
            and min(x["cagr_differences"].values()) >= p["gates"]["material_excess_cagr"]
            and x["dd_pass"]
        )
    db = sqlite3.connect((HERE / "runtime/main_v2/strategy_store.db").as_uri() + "?mode=ro", uri=True)
    bids = [r[0] for r in db.execute("select artifact_id from bench_history")]
    measured = {r["artifact_id"]: r for r in results if r["complete"]}
    for aid, ann, drawdown, sharpe in db.execute(
        "select artifact_id,annual_return,max_drawdown,sharpe from bench_history"
    ):
        row = measured[aid]
        assert abs(ann - row["native_annual_return"]) < 2e-6
        assert abs(drawdown - row["max_drawdown"]) < 2e-6
        assert abs(sharpe - row["sharpe"]) < 2e-6
    db.close()
    assert sorted(bids) == sorted(x["artifact_id"] for x in results if x["complete"])
    decisions = {}
    for market, c in p["markets"].items():
        for name in ["COMBO", "HIGH", "MOM"]:
            rs = [x for x in results if x["market"] == market and x["name"] == name]
            decisions[market + "_" + name] = (
                "HISTORICAL_MODEL_THRESHOLD_PASS"
                if all(x.get("historical_threshold_pass", False) for x in rs)
                else "REJECTED"
                if any(x["complete"] and not x["historical_threshold_pass"] for x in rs)
                else "UNKNOWN"
            )
    save(
        HERE / "verification.json",
        {
            "accounts": results,
            "decisions": decisions,
            "native_runs": len(rows),
            "complete": len(bids),
            "unknown": len(rows) - len(bids),
            "bench_rows": len(bids),
            "nav_rows": sum(x.get("equity_rows", 0) for x in results),
            "fills": sum(x.get("fill_count", 0) for x in results),
            "no_forward_gate": True,
            "orders_submitted": 0,
            "reconciler_hashes": {str(f): sha(f) for f in [Path(us.__file__), Path(hk.__file__), Path(__file__)]},
        },
    )
    print(decisions)


if __name__ == "__main__":
    main()
