"""Close the date-source phase, leaving the full strategy objective active."""
from datetime import datetime, timezone
from pathlib import Path
import re

from common import HERE, read, save, sha


def main():
    protocol=read(HERE/"protocol.json")
    protected={**protocol["protected_hashes"],**protocol["source_hashes"],**protocol["input_hashes"]}
    for path,digest in protected.items():
        assert sha(path)==digest,path
    v=read(HERE/"validation.json")
    assert v["status"]=="PASS_SOURCE_DATE_ENGINEERING_ONLY"
    assert v["actual_native_runs"]==v["actual_SQLite_benches_read"]==v["disabled_artifacts"]==4
    assert v["native_NAV_rows_reconciled"]==80 and v["actual_fills_reconciled"]==8
    assert all(v["contractual_vs_processing_session_financial_parity"].values())
    source=read(HERE/"source_contract_validation.json")
    assert source["cumulative_conditional_event_contracts"]==176 and source["remaining_source_contracts"]==0
    assert source["new_native_per_share_marks"]==39 and len(read(HERE/"all_event_facts.json"))==176
    assert read(HERE/"combined_native_per_share_reconciliation.json")["actual_mark_rows_compared"]==3768
    assert len(read(HERE/"coverage_summary.json")["cumulative_late_final_event_ids"])==40
    save(HERE/"next_steps.json",{"overall_goal_status":"ACTIVE","phase_done":"176 source contracts;3768 combined native per-share matches;4 actual native date-account checks and SQLite benches",
         "source_contract_gaps":0,"whole_universe_strategy_admission":"NOT_ADMITTED",
         "remaining_work":["Implement causal native total-return/factor input contract; keep economic feature index distinct from executable account returns",
             "Retain unsupported corporate-action limits and issuer-payment/broker-credit assumptions",
             "Prefix invariance for future notices/FX and historical-data truncation",
             "Re-run registry factors/factor_analysis, supported SignalEngine, native hypothesis/config/backtest/bench readback",
             "Joint US/HK return, profit, campaign-win and drawdown gates; independent validation"],
         "corrected_US_HK_strategy_result":"UNKNOWN","no_orders_deployment_or_services_changed":True})
    links=re.findall(r'\]\(([^)]+)\)',(HERE/"README.md").read_text())
    local=[x for x in links if not x.startswith(("https://","http://"))]
    assert all(x=="completion.json" or (HERE/x).exists() for x in local)
    files=[p for p in HERE.rglob("*") if p.is_file() and p.name!="completion.json" and "__pycache__" not in p.parts]
    evidence={str(p):sha(p) for p in files}
    save(HERE/"completion.json",{"completed_at_utc":datetime.now(timezone.utc).isoformat(),"phase_status":"SOURCE_CONTRACT_COVERAGE_AND_NATIVE_DATE_ENGINEERING_COMPLETE",
         "overall_goal_status":"ACTIVE","new_conditional_event_contracts":2,"cumulative_conditional_source_contracts":176,"remaining_source_contracts":0,
         "visually_observed_relevant_PDF_pages":5,"new_native_per_share_marks":39,"combined_native_per_share_rows_equal":3768,
         "actual_native_engineering_runs":4,"actual_SQLite_benches_read":4,"disabled_engineering_artifacts":4,"native_NAV_rows_reconciled":80,"actual_fills_reconciled":8,
         "new_strategy_candidates":0,"new_engine_test_runs":0,"corrected_US_HK_returns_profit_campaign_win":"UNKNOWN","independent_strategy_validation":False,
         "whole_universe_strategy_admission":"NOT_ADMITTED_PENDING_CAUSAL_FEATURE_REPAIR_AND_NATIVE_STRATEGY_RUNS",
         "protected_and_input_hashes_checked":len(protected),"frozen_hashes":protected,"evidence_hashes":evidence,"report_local_links_checked":len(local),
         "no_orders_deployment_or_services_changed":True})
    print({"phase_complete":True,"goal_active":True,"source_contracts":176,"actual_native_runs":4,"bench_readbacks":4,"protected_hashes":len(protected),"evidence_files":len(evidence)})


if __name__=="__main__":
    main()
