"""Reconcile recorded native accounts and check input clocks/target formation."""
from datetime import datetime, timezone
import importlib.util
import sqlite3

import pandas as pd

from common import HERE, ROOT, RESEARCH as R, read, save, sha


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    p = read(HERE / "protocol.json")
    prep = read(HERE / "prepared.json")
    receipts = read(HERE / "eps_receipt.json")
    for path, digest in receipts["sources"].items():
        assert sha(path) == digest, path
    for path, digest in prep["factor_hashes"].items():
        assert sha(path) == digest, path
    rows = read(HERE / "runtime/main_v1/accounts.json")
    assert len(rows) == len(p["names"]) * len(p["costs"]) * len(p["claim_cases"])
    verifier_path = R / "paper_factor_rd_20261106_v1/verify_native.py"
    verifier = load_module("existing_native_cash_reconciler", verifier_path)
    verifier.HERE = HERE
    results = [verifier.verify_account(row) for row in rows]
    # Read actual persisted bench rows, not just the serialized success flag.
    db = sqlite3.connect((HERE / "runtime/main_v1/strategy_store.db").as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    bench_rows = [dict(r) for r in db.execute("SELECT * FROM bench_history")]
    db.close()
    expected_bench_ids = {r["artifact_id"] for r in results if r["complete"]}
    assert {r["artifact_id"] for r in bench_rows} == expected_bench_ids
    assert len(bench_rows) == len(expected_bench_ids)
    for row in results:
        if not row["complete"]:
            continue
        run = __import__("pathlib").Path(row["run_dir"])
        equity = pd.read_csv(run / "artifacts/equity.csv", index_col=0, parse_dates=True).equity
        # Include starting capital in the peak sequence so initial losses count.
        peak = equity.cummax().clip(lower=p["initial_cash"])
        row["max_drawdown_recomputed"] = float((equity / peak - 1).min())
        assert abs(row["max_drawdown_recomputed"] - row["max_drawdown"]) < 2e-6
        prov = read(run / "research_provenance.json")
        assert all(sha(path) == digest for path, digest in prov["bridge_input_hashes"].items())
        assert row["equity_rows"] == 939
    controls = {(r["name"], r["cost"], r["claim"]): r for r in results if r["complete"]}
    for row in results:
        if row["complete"]:
            row["cagr_differences"] = {name: row["calendar_cagr"] - controls[(name, row["cost"], row["claim"])]["calendar_cagr"] for name in ["SPY", "MTUM", "QQQ", "INCUMBENT"]}
    # Unshifted SignalEngine targets independently match precomputed Python sorts.
    signal = load_module("sue_target_check", HERE / "signal_template.py")
    data = {m["symbol"]: pd.read_csv(m["path"], index_col=0, parse_dates=True) for m in prep["price_manifest"] if m["symbol"][:-3] not in {"QUAL", "QQQ", "MTUM"}}
    decisions = read(HERE / "inputs/decisions.json")
    cells = 0
    for name in ["SUE", "M12_COMMON", "COMMON_EQ"]:
        signal.MODE = name
        targets = signal.SignalEngine().generate(data)
        for day, decision in decisions.items():
            for s, series in targets.items():
                actual = float(series.get(pd.Timestamp(day), 0))
                assert abs(actual - decision["allocations"][name]["weights"].get(s[:-3], 0)) < 1e-10
                cells += 1
    # Check every retained snapshot's time, quarter length and source value.
    import exchange_calendars as xcals
    schedule = xcals.get_calendar("XNYS", start="2020-01-01", end="2027-01-01").schedule
    clocks = 0
    for path in (HERE / "inputs/issuers").glob("*.json"):
        issuer = read(path)
        records = {r["accession"]: r for r in issuer["records"]}
        for day, snap in issuer["snapshots"].items():
            if snap["value"] is None:
                continue
            asof = pd.Timestamp(schedule.loc[day, "close"]) + pd.Timedelta(minutes=5)
            assert pd.Timestamp(snap["available_at"]) <= asof
            assert 0 <= (asof.date() - pd.Timestamp(snap["period_end"]).date()).days <= 183
            assert 75 <= (pd.Timestamp(snap["period_end"]) - pd.Timestamp(snap["start"])).days + 1 <= 105
            assert snap["value"] == records[snap["accession"]]["value"]
            clocks += 1
    summary = {"at_utc": datetime.now(timezone.utc).isoformat(), "accounts": results, "complete": sum(r["complete"] for r in results), "incomplete": sum(not r["complete"] for r in results),
        "actual_bench_rows": len(bench_rows), "native_nav_rows_verified": sum(r.get("equity_rows", 0) for r in results),
        "native_fills_verified": sum(r.get("fill_count", 0) for r in results), "native_shifted_target_cells_verified": sum(r.get("target_cells_checked", 0) for r in results),
        "independent_unshifted_target_cells": cells, "snapshot_clock_checks": clocks, "raw_input_hash_checks": len(receipts["sources"]),
        "reused_recorded_cash_reconciler": {"path": str(verifier_path), "sha256": sha(verifier_path)}, "source_new_factor_hash": sha(ROOT / "agent/src/factors/zoo/core/sue_monthly.py"),
        "all_complete_nav_and_cash_reconciled": True, "orders_submitted": 0}
    save(HERE / "verification.json", summary)
    print({k: summary[k] for k in ["complete", "incomplete", "actual_bench_rows", "native_nav_rows_verified", "native_fills_verified", "snapshot_clock_checks"]})
    print([{k: r[k] for k in ["key", "calendar_cagr", "max_drawdown"]} for r in results if r["complete"] and r["claim"] == "gross"])


if __name__ == "__main__":
    main()
