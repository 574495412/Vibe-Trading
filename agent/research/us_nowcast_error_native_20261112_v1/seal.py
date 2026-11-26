"""Seal both native input and account checkpoints without claiming target success."""

import hashlib
from pathlib import Path
import sqlite3

from common import HERE, ROOT, read, save


def main():
    source = Path(read(HERE / "protocol.json")["input_study"])
    assert not (HERE / "evidence_manifest.json").exists() and not (source / "evidence_manifest.json").exists()
    cache = {}

    def sha(path):
        path = Path(path)
        stat = path.stat()
        key = stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns
        if key not in cache:
            cache[key] = hashlib.sha256(path.read_bytes()).hexdigest()
        return cache[key]

    result = read(HERE / "results.json")
    assert (
        result["native_attempts"]
        == result["actual_successful_native_accounts"]
        == result["actual_initial_bench_rows"]
        == 8
    )
    assert not result["failed_accounts"] and not result["goal_complete"] and not result["selected_new_candidate"]
    assert not any(a["meets_50_25"] for a in result["accounts"])
    assert len(result["matched_baseline_checks"]) == 2 and all(
        c["equity_positions_targets_exact_equal"] for c in result["matched_baseline_checks"]
    )
    batch = HERE / "runtime/accounts_v1"
    completion = read(batch / "completion.json")
    assert completion["attempts"] == completion["tool_success"] == 8 and not completion["source_drift"]
    fields = read(HERE / "native_field_audit.json")
    assert fields["native_score_field_cells_verified"] == 164568 and fields["native_default_csv_parser_exact"]
    screen = read(HERE / "screen_summary.json")
    assert (
        screen["monthly_decisions"] == 42
        and screen["known_states"] == 42
        and screen["hot_states"] == 19
        and screen["cool_states"] == 23
    )
    assert (
        screen["native_factor_analysis_calls"] == 0 and read(HERE / "runtime/inputs_recent/factor_receipts.json") == []
    )
    raw = read(source / "results.json")
    assert raw["independent_raw_tooltip_states"] == 53432 and raw["known_model_errors"] == raw["initial_actuals"] == 112
    assert raw["future_point_mutation_and_deletion_exact"] and raw["unknown_model_errors"] == 0
    assert "47 passed" in (source / "tests_final_reconciled.log").read_text()
    assert "1 failed, 44 passed" in (source / "tests_initial.log").read_text()
    assert read(source / "results_v0_schema_rejected.json")["status_counts"] == {
        "unknown_measurement_mismatch:transformation": 112
    }
    assert read(source / "published_precision_reconciliation.json")["rounded_one_decimal_matches"] == 112
    # Initial owner versions remain provable even after the canonical-label fix.
    for original, digest in read(source / "implementation_freeze.json").items():
        archived = source / "runtime/initial_owner_sources" / Path(original).relative_to(ROOT)
        assert sha(archived) == digest, archived
    for archived, digest in read(source / "final_implementation_hashes.json").items():
        assert sha(archived) == digest, archived
    with sqlite3.connect((batch / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("SELECT COUNT(*) FROM bench_history").fetchone()[0] == 8
        assert (
            db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled' AND disabled_at IS NOT NULL").fetchone()[
                0
            ]
            == 8
        )
        for row in result["accounts"]:
            assert db.execute(
                "SELECT run_dir,bench_type FROM bench_history WHERE artifact_id=?", (row["artifact_id"],)
            ).fetchall() == [(row["run_dir"], "initial")]
            run = Path(row["run_dir"])
            assert (
                read(run / "state.json")["status"] == "success"
                and read(run / "backtest_tool_receipt.json")["bench_record"]["status"] == "recorded"
            )
    prep = read(HERE / "runtime/inputs_recent/prepared.json")
    deps = {}
    for mapping in [
        read(source / "protocol.json")["inputs"],
        read(HERE / "protocol.json")["inputs"],
        prep["source_and_input_hashes"],
        prep["markets"]["US"]["input_hashes"],
        read(batch / "batch_manifest.json")["source_hashes"],
    ]:
        for path, digest in mapping.items():
            assert sha(path) == digest, path
            deps[path] = digest
    assert sha(HERE / "protocol.json") == prep["protocol_sha256"]
    for receipt in read(source / "runtime/reference/data_receipts.json"):
        assert receipt["status"] == 200 and sha(receipt["path"]) == receipt["sha256"]
    archive = HERE / "runtime/final_owner_sources"
    archive.mkdir(exist_ok=False)
    for relative in [
        "agent/tests/test_cleveland_nowcast.py",
        "agent/src/skills/factor-research/SKILL.md",
        "agent/src/skills/strategy-dev-manager/SKILL.md",
    ]:
        target = archive / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / relative).read_bytes())
    input_files = {
        str(p): sha(p)
        for p in sorted(source.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and p.name != "evidence_manifest.json"
    }
    save(
        source / "evidence_manifest.json",
        dict(
            files=input_files,
            dependencies=read(source / "protocol.json")["inputs"],
            native_input_checkpoint_complete=True,
            native_accounts=0,
            new_factors=0,
            native_factor_analysis_calls=0,
            known_model_errors=112,
            source_states=53432,
            tests_passed=47,
            market_consensus=False,
            historical_first_seen_certified=False,
            prior_rejection_preserved=True,
            broader_goal_complete=False,
        ),
    )
    deps[str(source / "evidence_manifest.json")] = sha(source / "evidence_manifest.json")
    files = {
        str(p): sha(p)
        for p in sorted(HERE.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and p.name not in {"seal.log", "evidence_manifest.json"}
    }
    save(
        HERE / "evidence_manifest.json",
        dict(
            files=files,
            dependencies=deps,
            research_batch_complete=True,
            broader_goal_complete=False,
            native_accounts=8,
            actual_initial_benches=8,
            exact_original_controls=2,
            isolated_clones_disabled=8,
            native_factor_analysis_calls=0,
            tests_passed=47,
            independent_state_checks=42,
            known_model_errors=112,
            all_new_macro_rules_rejected=True,
            independent_oos=False,
            production_eligible=False,
            new_market_requests=0,
            new_dividend_requests=0,
            new_corporate_action_requests=0,
            orders_submitted=0,
            services_changed=0,
        ),
    )
    print(
        "SEALED_NOWCAST_ERRORS",
        len(input_files),
        "input files;",
        len(files),
        "account files;",
        len(deps),
        "dependencies;8 native benches;goal incomplete",
    )


if __name__ == "__main__":
    main()
