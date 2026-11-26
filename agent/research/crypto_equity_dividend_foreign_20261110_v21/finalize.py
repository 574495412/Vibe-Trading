"""Freeze a completed source subset while keeping the strategy goal active."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import re

from common import HERE, ROOT, read, save, sha


def main():
    protocol = read(HERE / "source_contract_protocol.json")
    protected = {**read(HERE / "initial_state.json")["protected_hashes"], **protocol["input_hashes"]}
    for path, digest in protected.items():
        assert sha(path) == digest, path
    assert sha(ROOT / "agent/backtest/engines/timed_dividends.py") == protocol["native_owner_hash"]
    assert sha(protocol["session_axis_path"]) == protocol["session_axis_sha256"]
    validation = read(HERE / "source_contract_validation.json")
    assert validation["status"] == "PASS_CONDITIONAL_SOURCE_CONTRACTS_AND_NATIVE_PER_SHARE_ONLY"
    assert validation["new_events"] == 18 and validation["native_per_share_rows_reconciled"] == 517
    assert validation["cumulative_conditional_source_contracts"] == 174 and validation["remaining_of_176"] == 2
    assert validation["whole_universe_admission"] == "NOT_ADMITTED"
    coverage = read(HERE / "coverage_summary.json")
    assert len(coverage["cumulative_late_final_event_ids"]) == 40
    assert len(read(HERE / "legacy_native_feature_reconciliation.json")) == 18
    missing = read(HERE / "remaining_event_inventory.json")
    assert Counter(f["symbol"] for f in missing) == {"0941.HK": 1, "2800.HK": 1}
    pages = read(HERE / "page_render_receipts.json")
    assert len(pages) == len({(str(Path(r["path"]).resolve()), r["page"]) for r in pages}) == 50
    for row in pages:
        assert row["visually_observed"] and row["relevant_fields_match_extraction"]
        assert sha(row["path"]) == row["source_sha256"] and sha(row["render_path"]) == row["render_sha256"]
    captures = [read(p) for p in (HERE / "sources").glob("*/receipt.json")]
    assert len(captures) == 15
    for r in captures:
        assert r["status"] == "captured" and r["http_status"] == 200 and sha(r["path"]) == r["sha256"]
    save(HERE / "next_steps.json", {"overall_goal_status": "ACTIVE",
         "phase_done": "18 foreign conditional contracts, 50 relevant page views, 517 native per-share checks",
         "source_coverage": "174/176 conditional source contracts, including 8 newly reconstructed ordinary ex-dates",
         "whole_universe_admission": "NOT_ADMITTED", "remaining_event_contracts": 2,
         "next_source_routes": ["China Mobile 2023 issuer date vs actual-session weather evidence", "TraHK 2025 April independent publication timestamp"],
         "remaining_native_work": ["Causal native total-return feature implementation and future-data prefix checks",
              "factor registry/factor_analysis and supported SignalEngine interfaces",
              "Native hypothesis/configuration/SignalEngine/backtest/bench chain with actual result readback",
              "Joint net-return, profit, campaign-win and drawdown comparison; independent validation"],
         "corrected_US_HK_strategy_result": "UNKNOWN", "no_orders_deployment_or_services_changed": True})
    links = re.findall(r'\]\(([^)]+)\)', (HERE / "README.md").read_text())
    local = [x for x in links if not x.startswith(("https://", "http://"))]
    assert all(x == "completion.json" or (HERE / x).exists() for x in local)
    files = [p for p in HERE.rglob("*") if p.is_file() and p.name != "completion.json" and "__pycache__" not in p.parts]
    evidence = {str(p): sha(p) for p in files}
    save(HERE / "completion.json", {"completed_at_utc": datetime.now(timezone.utc).isoformat(),
         "phase_status": "CONDITIONAL_SOURCE_SUBSET_AND_NATIVE_PER_SHARE_CHECKS_COMPLETE", "overall_goal_status": "ACTIVE",
         "new_conditional_source_contracts": 18, "new_issuer_explicit_ex_dates": 10, "new_reconstructed_ex_dates": 8,
         "visually_verified_relevant_pages": 50, "native_per_share_rows": 517, "legacy_native_feature_rows_checked": 18,
         "cumulative_conditional_source_contracts": 174, "remaining_event_contracts": 2,
         "new_raw_pdf_captures": 15, "whole_universe_admission": "NOT_ADMITTED",
         "native_owner_hash": protocol["native_owner_hash"], "new_engine_test_runs": 0,
         "new_native_account_runs": 0, "new_benches": 0, "new_strategy_candidates": 0,
         "corrected_US_HK_return_profit_campaign_win": "UNKNOWN", "independent_strategy_validation": False,
         "protected_and_input_hashes_checked": len(protected), "frozen_hashes": protected, "evidence_hashes": evidence,
         "report_local_links_checked": len(local), "no_orders_deployment_or_services_changed": True})
    print({"phase_complete": True, "goal_active": True, "hashes_verified": len(protected),
           "evidence_files": len(evidence), "conditional_source_contracts": 174, "remaining": 2})


if __name__ == "__main__":
    main()
