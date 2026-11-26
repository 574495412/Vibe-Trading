"""Read-only native-artifact audit and fixed protocol assessment."""
import argparse
from dataclasses import asdict
import importlib.util
import os
from pathlib import Path
import sqlite3
import sys

from common import HERE, ROOT, read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    prep = read(HERE / "runtime" / args.prepared / "prepared.json")
    manifest = read(out / "batch_manifest.json")
    protocol = read(out / "protocol.json")
    assert sha(HERE / "protocol.json") == prep["protocol_sha256"]
    for path, digest in {**prep["source_and_input_hashes"], **manifest["source_hashes"]}.items():
        if sha(path) != digest:
            archive = read(out / "owner_source_archive.json").get(path)
            assert archive and archive['sha256'] == digest and sha(archive['path']) == digest, path
    for market in prep["markets"].values():
        for path, digest in market["input_hashes"].items():
            assert sha(path) == digest, path
    rows = read(out / "accounts.json")
    expected = {(m, p, c) for m, r in protocol["markets"].items() for p in r["policies"] for c in protocol["costs"]}
    assert len(rows) == len(expected) + 2
    assert {(r["market"], r["policy"], r["cost"]) for r in rows if r["claim"] == "zero"} == expected
    assert {(r["market"],r["policy"],r["cost"]) for r in rows if r["claim"] == "zero_right_ceiling"} == {("US","price2","standard"),("US","price2","stress")}
    # Reuse the existing independent scalar target, settlement, fill and NAV
    # reconstruction rather than another account calculator for research.
    import audit_cash as module
    old = HERE / "audit_cash.py"
    audited = []
    with sqlite3.connect((out / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in rows:
            audited.append(module.audit_account(row, prep["markets"][row["market"]], protocol, db))
    comparisons = []
    for row in audited:
        baseline = next(r for r in audited if r["market"] == row["market"] and r["policy"] == ("momentum_volume" if row["policy"] in {"full3","momentum_volume"} and row["market"] == "US" else "momentum") and r["cost"] == row["cost"])
        if row["complete"] and baseline["complete"]:
            comparisons.append({"market": row["market"], "policy": row["policy"], "cost": row["cost"], "claim": row["claim"],
                                "cagr_delta_vs_momentum": row["calendar_cagr"] - baseline["calendar_cagr"],
                                "drawdown_delta_vs_momentum": row["max_drawdown"] - baseline["max_drawdown"]})
    decisions = {}
    for market, rules in protocol["markets"].items():
        for policy in rules["policies"]:
            samples = [r for r in audited if r["market"] == market and r["policy"] == policy and r["claim"] == "zero"]
            complete = len(samples) == 2 and all(r["complete"] for r in samples)
            economic = complete and all(r["sharpe"] > .5 and r["max_drawdown"] > -.3 and r["total_return"] > 0 for r in samples)
            matched = [r for r in comparisons if r["market"] == market and r["policy"] == policy and r["claim"] == "zero"]
            paired = complete and len(matched) == 2 and (policy == "momentum" or all(r["cagr_delta_vs_momentum"] > 0 for r in matched))
            decisions[f"{market}_{policy}"] = {"complete": complete, "minimum_economic_gate": economic,
                                               "paired_gate": bool(paired), "historical_candidate": bool(economic and paired),
                                               "independent_oos": False, "production_eligible": False, "data_and_rights_limits_still_apply": True}
    result_payload = {"protocol_sha256": sha(HERE / "protocol.json"), "batch": str(out), "accounts": audited,
                                 "paired_comparisons": comparisons, "decisions": decisions,
                                 "orders_submitted": 0, "services_changed": 0,
                                 "verification": {"source_hashes": True, "actual_sqlite_bench": True,
                                                  "independent_target_cash_nav_fill_audit": True,
                                                  "equity_rows": sum(r.get("equity_rows", 0) for r in audited),
                                                  "fills": sum(r.get("fill_count", 0) for r in audited),
                                                  "target_cells": sum(r.get("target_cells_checked", 0) for r in audited)},
                      "audit_source_hashes": {str(p): sha(p) for p in [Path(__file__), old, HERE / "common.py"]}}
    save(out / "verified_results.json", result_payload)
    save(HERE / "results.json", result_payload)
    # Use owning lifecycle API to preserve failures; never activate a pilot.
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve() == (out / "strategy_store.db").resolve()
    lifecycle = []
    for row in audited:
        d = decisions[f"{row['market']}_{row['policy']}"]
        if True:  # All remain research-only while source/rights/independent validation is incomplete.
            receipt = SdmStatusTool().execute(action="disable", artifact_id=row["artifact_id"],
                reason="Research-only: data/rights/independent validation limits retained; preserve all native benches")
            lifecycle.append({"key": row["key"], "result": read_json(receipt)})
    save(out / "evaluation_receipts.json", lifecycle)
    print("AUDITED", len(audited), "complete", sum(r["complete"] for r in audited), flush=True)
    print(decisions, flush=True)


def read_json(value):
    import json
    return json.loads(value)


if __name__ == "__main__":
    main()
