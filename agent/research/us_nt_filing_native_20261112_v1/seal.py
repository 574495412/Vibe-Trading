"""Seal source study and post-result attribution with no NT-alpha promotion."""

import hashlib
from pathlib import Path
import sqlite3

from common import HERE, ROOT, read, save


def main():
    control = HERE.parent / "nt_coverage_attribution_native_20261112_v1"
    assert not (HERE / "evidence_manifest.json").exists() and not (control / "evidence_manifest.json").exists()
    cache = {}

    def digest(path):
        path = Path(path)
        stat = path.stat()
        key = stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns
        if key not in cache:
            cache[key] = hashlib.sha256(path.read_bytes()).hexdigest()
        return cache[key]

    r = read(HERE / "results.json")
    c = read(control / "results.json")
    assert r["native_attempts"] == r["actual_successful_native_accounts"] == r["actual_initial_bench_rows"] == 6
    assert c["native_attempts"] == c["actual_successful_native_accounts"] == c["actual_initial_bench_rows"] == 2
    assert not r["failed_accounts"] and not r["selected_new_candidate"] and not r["goal_complete"]
    assert not c["nt_specific_incremental_funded_return_observed"] and c["post_result_control_not_candidate"]
    assert all(not a["meets_50_25"] for a in r["accounts"])
    assert len(r["matched_baseline_checks"]) == 2 and all(
        x["equity_positions_targets_exact_equal"] for x in r["matched_baseline_checks"]
    )
    assert (
        "22 passed" in (HERE / "tests_reconciled.log").read_text()
        and "1 failed, 21 passed" in (HERE / "tests_initial.log").read_text()
    )
    verified = read(HERE / "independent_verification.json")
    assert (
        verified["raw_filing_rows"] == 856579
        and verified["issuer_month_states"] == 20790
        and verified["actual_future_event_deletion_states"] == 20790
    )
    assert (
        verified["metadata_conflicting_archives"] == 94
        and verified["registry_metadata_correction_preserved_input_bytes"]
    )
    assert read(HERE / "screen_summary.json")["native_factor_analysis_calls"] == 15
    assert len(read(HERE / "runtime/inputs_recent/factor_receipts.json")) == 15
    assert read(HERE / "native_field_audit.json")["native_score_field_cells_verified"] == 123426
    assert read(control / "native_field_audit.json")["native_score_field_cells_verified"] == 41142
    assert read(control / "financial_ledger_identity.json")["all_selected_economic_ledger_bytes_exact"]
    assert all(all(x["financial_paths_exact"].values()) for x in c["comparisons"])
    held = read(HERE / "held_event_and_path_audit.json")
    assert all(not row["baseline_held_known_NT_at_decisions"] for row in held["rows"])
    dependencies = {}
    disabled = benches = 0
    for study, result, expected_artifacts in [(HERE, r, 7), (control, c, 2)]:
        batch = study / "runtime/accounts_v1"
        prep = read(study / "runtime/inputs_recent/prepared.json")
        complete = read(batch / "completion.json")
        assert (
            complete["attempts"] == complete["tool_success"] == len(result["accounts"]) and not complete["source_drift"]
        )
        assert digest(study / "protocol.json") == prep["protocol_sha256"]
        mappings = [
            read(study / "protocol.json")["inputs"],
            prep["source_and_input_hashes"],
            prep["markets"]["US"]["input_hashes"],
            read(batch / "batch_manifest.json")["source_hashes"],
        ]
        for mapping in mappings:
            for path, sha in mapping.items():
                assert digest(path) == sha, path
                dependencies[path] = sha
        with sqlite3.connect((batch / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
            count = db.execute("SELECT COUNT(*) FROM bench_history").fetchone()[0]
            assert count == len(result["accounts"])
            benches += count
            states = db.execute("SELECT status,disabled_at FROM artifacts").fetchall()
            assert len(states) == expected_artifacts and all(x[0] == "disabled" and x[1] for x in states)
            disabled += len(states)
            for account in result["accounts"]:
                run = Path(account["run_dir"])
                assert read(run / "state.json")["status"] == "success"
                assert read(run / "backtest_tool_receipt.json")["bench_record"]["status"] == "recorded"
                assert db.execute(
                    "SELECT run_dir,bench_type FROM bench_history WHERE artifact_id=?", (account["artifact_id"],)
                ).fetchall() == [(str(run), "initial")]
    assert benches == 8 and disabled == 9
    source_receipt = read(HERE / "runtime/reference/author_source_receipt.json")
    assert source_receipt["status"] == 200 and digest(source_receipt["path"]) == source_receipt["sha256"]
    for page in range(1, 8):
        source = read(HERE / "runtime/reference" / ("native_document_page_" + str(page) + ".json"))
        assert source["status"] == "ok" and not source["truncated"] and source["ocr_pages"] == 0
    assert read(HERE / "runtime/reference/native_document_drift.json")["status"] == "ok"
    from src.factors.registry import Registry

    registry = Registry()
    core = registry.list(zoo="core")
    assert (
        len(core) == 82
        and sum(registry.get(k).meta["stage"] == "research" for k in core) == 73
        and registry.health()["failed"] == 0
    )
    archive = HERE / "runtime/final_owner_sources"
    archive.mkdir(exist_ok=False)
    for name in [
        "agent/tests/test_sec_nt_filings.py",
        "agent/tests/factors/test_core_registry.py",
        "agent/src/skills/factor-research/SKILL.md",
        "agent/src/skills/strategy-dev-manager/SKILL.md",
    ]:
        target = archive / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / name).read_bytes())
    control_files = {
        str(path): digest(path)
        for path in sorted(control.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts and path.name != "evidence_manifest.json"
    }
    save(
        control / "evidence_manifest.json",
        dict(
            files=control_files,
            dependencies=read(control / "runtime/inputs_recent/prepared.json")["source_and_input_hashes"],
            actual_initial_benches=2,
            native_accounts=2,
            post_result_control_not_candidate=True,
            incremental_NT_alpha=False,
            broader_goal_complete=False,
        ),
    )
    dependencies[str(control / "evidence_manifest.json")] = digest(control / "evidence_manifest.json")
    files = {
        str(path): digest(path)
        for path in sorted(HERE.rglob("*"))
        if path.is_file()
        and "__pycache__" not in path.parts
        and path.name not in {"evidence_manifest.json", "seal.log"}
    }
    save(
        HERE / "evidence_manifest.json",
        dict(
            files=files,
            dependencies=dependencies,
            research_batch_complete=True,
            broader_goal_complete=False,
            primary_native_accounts=6,
            post_result_native_controls=2,
            total_actual_initial_benches=8,
            isolated_clones_disabled=9,
            native_factor_analysis_calls=15,
            tests_passed=22,
            source_filing_rows=856579,
            scalar_issuer_month_checks=20790,
            core_registry_count=82,
            core_research_stage_count=73,
            raw_prediction_rejected=True,
            incremental_NT_information_alpha_not_demonstrated=True,
            source_hypotheses_not_retuned=True,
            independent_oos=False,
            production_eligible=False,
            new_SEC_dataset_requests=0,
            new_market_requests=0,
            new_dividend_requests=0,
            new_corporate_action_requests=0,
            orders_submitted=0,
            services_changed=0,
        ),
    )
    print(
        "SEALED_NT_STUDY",
        len(files),
        "files;",
        len(control_files),
        "control files;",
        len(dependencies),
        "dependencies;8 actual benches,9 disabled clones;no NT alpha;goal incomplete",
    )


if __name__ == "__main__":
    main()
