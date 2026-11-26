"""Seal completed native evidence, preserving all rejection outcomes."""

import hashlib
from pathlib import Path
import sqlite3

from common import HERE, ROOT, read, save


def main():
    assert not (HERE / "evidence_manifest.json").exists()
    cache = {}

    def sha(path):
        path = Path(path)
        stat = path.stat()
        key = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
        if key not in cache:
            cache[key] = hashlib.sha256(path.read_bytes()).hexdigest()
        return cache[key]

    result = read(HERE / "results.json")
    assert (
        result["native_attempts"]
        == result["actual_successful_native_accounts"]
        == result["actual_initial_bench_rows"]
        == 12
    )
    assert not result["failed_accounts"] and not result["selected_new_candidate"] and not result["goal_complete"]
    assert not any(a["meets_50_25"] for a in result["accounts"]) and not any(
        g["passed"] for g in result["predictive_gates"]
    )
    assert len(result["matched_baseline_checks"]) == 2 and all(
        c["equity_positions_targets_exact_equal"] for c in result["matched_baseline_checks"]
    )
    assert "24 passed" in (HERE / "tests.log").read_text()
    batch = HERE / "runtime/accounts_v1"
    completion = read(batch / "completion.json")
    assert completion["attempts"] == completion["tool_success"] == 12 and not completion["source_drift"]
    fields = read(HERE / "native_field_audit.json")
    assert fields["native_score_field_cells_verified"] == 246852 and fields["native_default_csv_parser_exact"]
    independent = read(HERE / "independent_verification.json")
    assert independent["issuer_months"] == 20790 and independent["raw_fact_field_contracts"] == 60519
    assert independent["actual_prefix_deletion_checks"] == 495 and independent["security_month_ratio_cells"] == 41580
    screen = read(HERE / "screen_summary.json")
    assert screen["native_factor_analysis_calls"] == 18 and screen["coverage_controls_exact"]
    receipts = read(HERE / "runtime/inputs_recent/factor_receipts.json")
    assert len(receipts) == 18 and all(r["result"]["status"] == "ok" for r in receipts)
    with sqlite3.connect((batch / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("SELECT COUNT(*) FROM bench_history").fetchone()[0] == 12
        assert (
            db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled' AND disabled_at IS NOT NULL").fetchone()[
                0
            ]
            == 13
        )
        for row in result["accounts"]:
            assert db.execute(
                "SELECT run_dir,bench_type FROM bench_history WHERE artifact_id=?", (row["artifact_id"],)
            ).fetchall() == [(row["run_dir"], "initial")]
            run = Path(row["run_dir"])
            assert read(run / "state.json")["status"] == "success"
            assert read(run / "backtest_tool_receipt.json")["bench_record"]["status"] == "recorded"
    prep = read(HERE / "runtime/inputs_recent/prepared.json")
    dependencies = {}
    snapshot = read(HERE / "runtime/snapshots/snapshot_receipt.json")
    for mapping in [
        read(HERE / "protocol.json")["inputs"],
        prep["source_and_input_hashes"],
        prep["markets"]["US"]["input_hashes"],
        snapshot["source_dependencies"],
        read(batch / "batch_manifest.json")["source_hashes"],
    ]:
        for path, digest in mapping.items():
            assert sha(path) == digest, path
            dependencies[path] = digest
    for receipt in read(HERE / "source_receipts.json"):
        assert sha(receipt["path"]) == receipt["sha256"]
        dependencies[receipt["path"]] = receipt["sha256"]
    assert sha(HERE / "protocol.json") == prep["protocol_sha256"]
    from src.factors.registry import Registry

    registry = Registry()
    core = registry.list(zoo="core")
    assert len(core) == 81 and sum(registry.get(k).meta["stage"] == "research" for k in core) == 72
    assert registry.health()["failed"] == 0
    archive = HERE / "runtime/final_owner_sources"
    archive.mkdir(exist_ok=False)
    for relative in [
        "agent/tests/test_sec_operating_costs.py",
        "agent/tests/factors/test_core_registry.py",
        "agent/src/skills/factor-research/SKILL.md",
        "agent/src/skills/strategy-dev-manager/SKILL.md",
    ]:
        source = ROOT / relative
        target = archive / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        dependencies[str(target)] = sha(target)
    files = {
        str(p): sha(p)
        for p in sorted(HERE.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and p.name not in {"seal.log", "evidence_manifest.json"}
    }
    save(
        HERE / "evidence_manifest.json",
        dict(
            files=files,
            dependencies=dependencies,
            research_batch_complete=True,
            broader_goal_complete=False,
            native_accounts=12,
            actual_initial_benches=12,
            exact_original_controls=2,
            isolated_clones_disabled=13,
            native_factor_analysis_calls=18,
            tests_passed=24,
            raw_fact_field_contracts=60519,
            core_registry_count=81,
            core_research_stage_count=72,
            all_new_candidates_rejected=True,
            independent_oos=False,
            production_eligible=False,
            source_hypotheses_not_retuned=True,
            new_SEC_requests=0,
            new_market_requests=0,
            new_dividend_requests=0,
            new_corporate_action_requests=0,
            orders_submitted=0,
            services_changed=0,
        ),
    )
    print(
        "SEALED_OPERATING_COSTS",
        len(files),
        "files,",
        len(dependencies),
        "dependencies;12 native benches;broader goal incomplete",
    )


if __name__ == "__main__":
    main()
