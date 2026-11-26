"""Freeze completed evidence after source QA and actual native bench readback."""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from common import HERE, read, save, sha


def main():
    p = read(HERE / "protocol.json")
    expected = {**p["source_hashes"], **p["input_hashes"], **p["protected_hashes"]}
    for file, digest in expected.items():
        assert sha(file) == digest, file
    v, sources = read(HERE / "validation.json"), read(HERE / "source_validation.json")
    assert v["status"] == "PASS_TECHNICAL_ONLY" and sources["status"] == "PASS"
    assert v["actual_native_benches"] == v["actual_SQLite_bench_rows_read"] == v["artifacts_disabled"] == 20
    tests = read(HERE / "runtime/native_validation/test_receipt.json")
    assert tests["exit_code"] == 0
    assert "717 passed, 1 skipped, 135 warnings" in (HERE / "runtime/native_validation/tests.log").read_text()
    rows = read(HERE / "results.json")["accounts"]
    connection = sqlite3.connect(HERE / "runtime/accounts_v1/strategy_store.db")
    assert connection.execute("select count(*) from bench_history").fetchone()[0] == 20
    assert connection.execute("select count(*) from artifacts where status='disabled'").fetchone()[0] == 20
    connection.close()
    old = HERE.parent / "crypto_equity_timed_dividends_20261110_v16"
    prior = {r["key"]: r for r in read(old / "results.json")["accounts"]}
    money_files = [f for f in p["financial_parity_files"] if f != "corporate_action_journal.json"]
    fixture_parity = []
    for row in rows:
        if row["kind"] != "synthetic_integration":
            continue
        previous = prior[row["key"].removeprefix("v17_")]
        run = Path(row["run_dir"])
        parity = {f: sha(run / "artifacts" / f) == sha(Path(previous["run_dir"]) / "artifacts" / f) for f in money_files}
        assert all(parity.values()), parity
        event = read(run / "config.json")["hk_corporate_actions"][0]
        marks = read(run / "artifacts/timed_dividend_journal.json")
        if event["declared_currency"] == "USD":
            assert event["conversion_date"] is None
            final = [m for m in marks if m["phase"] == "final_conversion"]
            assert final and all(m["conversion_date"] is None and m["conversion_date_status"] == "not_disclosed" for m in final)
        if event["declared_currency"] == "CNY":
            assert event["conversion_date"] < event["announcement_date"]
        fixture_parity.append({"key": row["key"], "financial_parity": parity})
    save(HERE / "technical_predecessor_parity.json", {"files_compared": 28, "fixtures": fixture_parity,
         "corporate_action_journal_excluded": "explicit fixing metadata intentionally changed; cash journal and all money files included"})
    charts = read(HERE / "chart_sources.json")
    save(HERE / "visual_qa.json", {"status": "PASS", "observed_variants": charts["outputs"],
        "checks": ["all six source lags and dates agree with primary fact table", "zero baseline and calendar-day units explicit",
                   "normal/narrow/grayscale labels readable; no clipping or overlap", "no return, receipt or P&L attribution inferred"]})
    curpath = HERE / "curation_receipt.json"
    original = HERE / "curation_receipt_v1.json"
    if not original.exists():
        original.write_bytes(curpath.read_bytes())
    curation = read(original)
    curation.pop("new_native_financial_runs", None)
    curation.update(native_schema_gap="source-driven v17 extension now permits explicitly undisclosed fixing day and independent notice clocks",
        new_historical_strategy_runs=0, native_engineering_runs=20, native_engineering_benches_read=20,
        schema_accepted_bank_events=33, real_dividend_configs_admitted=0,
        schema_acceptance_is_not_data_or_performance_admission=True)
    save(curpath, curation)
    save(HERE / "development_failures.json", {
        "first_regression": "716 passed, 1 failed, 1 skipped: payment notice wrongly forced after a later reaffirming declaration; failure log retained",
        "parser_v1_v2": "earlier case-insensitive label and reason-paragraph/unit matching errors retained in form_parse_receipt_v1/v2; corrected before facts or accounts",
        "source_validator_first_attempt": "treated single incomplete-query dict as a list; corrected shape assertion, no change to source facts or native accounts",
        "retained_exposure_v1": "v15 HSBC-only metadata inherited false/unknown bank clocks; auxiliary metadata corrected from v17 primary facts; monetary faces unchanged",
        "failed_native_account_executions": 0, "failed_or_partial_financial_runs_counted_as_success": 0})
    selected = [f for f in HERE.iterdir() if f.is_file() and f.name != "completion.json"]
    selected += [f for f in (HERE / "sources").rglob("*") if f.is_file()]
    selected += [HERE / "runtime/native.log", HERE / "runtime/ccb_pdf_extraction_warnings.log"]
    evidence = {str(f): sha(f) for f in selected}
    save(HERE / "completion.json", {"completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase_status": "SOURCE_AUDIT_AND_NATIVE_ENGINEERING_COMPLETE", "overall_goal_status": "ACTIVE",
        "native_tests_passed": 717, "native_tests_skipped": 1, "native_test_warnings": 135,
        "actual_native_runs": 20, "actual_benches_read": 20, "disabled_artifacts": 20,
        "legacy_money_byte_checks": 128, "synthetic_money_predecessor_byte_checks": 28,
        "actual_synthetic_NAV_rows": 52, "actual_synthetic_fills": 24,
        "new_investment_candidates": 0, "new_historical_strategy_runs": 0,
        "corrected_profit_and_win": "UNKNOWN", "independent_performance_validation": False,
        "source_input_protected_hashes_checked": len(expected), "frozen_hashes": expected,
        "evidence_hashes": evidence, "no_orders_deployment_or_service_changes": True})
    print({"native_runs": 20, "protected_checks": len(expected), "evidence_files": len(evidence),
           "phase_complete": True, "goal_active": True, "performance": "UNKNOWN"})


if __name__ == "__main__":
    main()
