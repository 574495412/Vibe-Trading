"""Close this bounded source phase without completing the strategy goal."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import re

from common import HERE, read, save, sha


def main():
    protocol = read(HERE / "source_contract_protocol.json")
    protected = {**protocol["protected_hashes"], **protocol["input_hashes"]}
    for path, digest in protected.items():
        assert sha(path) == digest, path
    v = read(HERE / "source_contract_validation.json")
    assert v["status"] == "PASS_SOURCE_CONTRACTS_AND_NATIVE_PER_SHARE_ONLY"
    assert v["eligible_events"] == 90 and v["native_per_share_rows_reconciled"] == 1819
    assert v["cumulative_bank_and_current_source_contracts"] == 123 and v["remaining_of_176"] == 53
    assert v["whole_universe_admission"] == "NOT_ADMITTED"
    coverage = read(HERE / "coverage_summary.json")
    assert len(coverage["cumulative_late_final_event_ids"]) == 30
    assert len(read(HERE / "legacy_native_feature_reconciliation.json")) == 90
    receipts = [read(f) for f in (HERE / "sources").glob("*/receipt.json")]
    captured = [r for r in receipts if r["status"] == "captured"]
    assert len(receipts) == len(captured) == 389
    for r in captured:
        assert r["http_status"] == 200 and sha(r["path"]) == r["sha256"]
    searches = read(HERE / "additional_discovery.json")
    assert len(searches) == 20 and all(s["complete"] for s in searches)
    for s in searches:
        assert sha(s["path"]) == s["sha256"]
    pages = read(HERE / "page_render_receipts.json")
    assert len(pages) == len({(str(Path(r["path"]).resolve()), r["page"]) for r in pages}) == 139
    assert all(r["visually_observed"] and r["relevant_fields_match_extraction"] for r in pages)
    beyond = [r["event_id"] for r in v["per_event"] if r["issuer_date_release_session"] is None]
    assert len(beyond) == 2
    save(HERE / "next_steps.json", {"overall_goal_status": "ACTIVE",
         "overall_goal": "Improve net returns, money profit and campaign win rate on both US and HK via native crypto-mechanism migration",
         "phase_done": "389 raw PDF captures / 139 relevant page views / 90 source contracts / 1819 native per-share checks",
         "source_coverage": "123 of 176; not a complete universe admission", "missing_events": 53,
         "next_source_routes": ["52 early narrative/component/revision contracts; see unresolved_event_inventory.json",
              "TraHK 2025-04-29 independent publication timestamp; PDF date and current API effect_date differ",
              "HKEX 7 early narratives have direct ex-date and cash/dispatch pages in early_HKD_contract_candidates.json",
              "AIA 2019 and HSBC 2024-05-09 ordinary/special components require explicit aggregation/reconciliation",
              "China Mobile 2023 actual ex-date revision; current candidate date hits are not admitted"],
         "remaining_native_work": ["Implement causal total-return features in the owning native module with future-data prefix checks",
              "Retain failures for unknown event contracts rather than dropping symbols or silently substituting final amounts",
              "Re-evaluate factor registry/factor_analysis and supported SignalEngine combinations",
              "Run full hypothesis/config/SignalEngine/backtest/bench chain and inspect actual results",
              "Joint return/profit/campaign-win/drawdown comparison and independent validation"],
         "independent_validation": False, "no_orders_deployment_or_services_changed": True})
    # completion.json is produced below, so allow that one forward link only.
    links = re.findall(r'\]\(([^)]+)\)', (HERE / "README.md").read_text())
    local = [link for link in links if not link.startswith(("https://", "http://"))]
    assert all(link == "completion.json" or (HERE / link).exists() for link in local)
    files = [p for p in HERE.rglob("*") if p.is_file() and p.name != "completion.json" and "__pycache__" not in p.parts]
    evidence = {str(p): sha(p) for p in files}
    save(HERE / "completion.json", {"completed_at_utc": datetime.now(timezone.utc).isoformat(),
         "phase_status": "SOURCE_SUBSET_AND_NATIVE_PER_SHARE_VALIDATION_COMPLETE",
         "overall_goal_status": "ACTIVE", "raw_PDF_captures": 389, "unique_raw_PDF_sha256": 385,
         "visually_verified_relevant_pages": 139, "new_eligible_source_contracts": 90,
         "native_per_share_rows": 1819, "legacy_native_feature_rows_checked": 90,
         "cumulative_source_contracts": 123, "remaining_event_contracts": 53,
         "cash_release_outside_frozen_axis": beyond, "whole_universe_admission": "NOT_ADMITTED",
         "new_native_account_runs": 0, "new_benches": 0, "new_strategy_candidates": 0,
         "new_engine_test_runs": 0, "corrected_US_HK_return_profit_campaign_win": "UNKNOWN",
         "independent_validation": False, "protected_and_input_hashes_checked": len(protected),
         "frozen_hashes": protected, "evidence_hashes": evidence,
         "report_local_links_checked": len(local), "no_orders_deployment_or_services_changed": True})
    print({"phase_complete": True, "goal_active": True, "hashes_verified": len(protected),
           "evidence_files": len(evidence), "source_contracts": 123, "remaining": 53})


if __name__ == "__main__":
    main()
