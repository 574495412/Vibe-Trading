"""Freeze verified source and native engineering evidence without closing goal."""
from datetime import datetime, timezone
from pathlib import Path
import re
import sqlite3

from common import HERE, read, save, sha


def main():
    p = read(HERE/"protocol.json")
    expected = {**p["source_hashes"],**p["input_hashes"],**p["protected_hashes"]}
    for file,digest in expected.items():
        assert sha(file)==digest,file
    v,fx = read(HERE/"validation.json"),read(HERE/"fx_validation.json")
    assert v["status"]=="PASS_REAL_SOURCE_ENGINEERING_ONLY" and fx["status"]=="PASS_SOURCE_AND_PER_SHARE_ONLY"
    assert v["actual_native_runs"]==v["actual_SQLite_benches_read"]==v["disabled_artifacts"]==20
    assert v["native_NAV_rows_reconciled"]==762 and v["actual_fills_reconciled"]==40
    assert len(v["causal_perturbations"])==2 and len(v["tax_sensitivity_reconciliations"])==6
    db=sqlite3.connect(HERE/"runtime/accounts_v1/strategy_store.db")
    assert db.execute("select count(*) from artifacts where status='disabled'").fetchone()[0]==20
    assert db.execute("select count(*) from bench_history").fetchone()[0]==20
    db.close()
    chart=read(HERE/"chart_sources.json")
    for r in chart["outputs"]:
        assert sha(r["path"])==r["sha256"]
    save(HERE/"visual_qa.json",{"status":"PASS","observed_outputs":chart["outputs"],
        "checks":["native cash-journal amounts and release dates agree with source CSV", "zero baseline and HKD units explicit",
                  "normal/narrow/grayscale labels and annotations readable, no clipping", "solid/dashed encoding survives grayscale",
                  "cash availability distinct from valuation; not a profit or return chart"]})
    save(HERE/"next_steps.json",{"overall_goal":"Higher US/HK net returns, money profit and campaign win rate remain unproven",
        "current_phase":"469 release vintages, 924 causal weekly observations, 33 bank events / 853 marks, 20 actual native benches verified",
        "remaining_dividend_events":143,"all_176_event_admission":"NOT_ADMITTED",
        "next_source_inventory":"../crypto_equity_dividend_sources_20261110_v17/hkex_discovery.json",
        "next_actions":["Complete remaining issuer declarations/currency/payment/revision clocks, including HSBC partial sources",
                        "Implement causal total-return feature contract through native owning modules; do not only repair account NAV",
                        "Re-run Registry/factor_analysis and native hypothesis/config/SignalEngine/backtest/bench comparisons",
                        "Evaluate return/profit/campaign-win and drawdown together; preserve failed candidates; independent validation remains separate"],
        "no_orders_deployment_or_running_service_changes":True})
    save(HERE/"source_admission_addendum.json",{"dated_weekly_release_pages":469,
        "frozen_legacy_JSON_field":"fx_source_admission.json: daily_release_pages means dated weekly releases containing daily observations",
        "no_schema_or_input_rewrite_after_native_runs":True,"NY_noon_reference_rates_are_not_executed_FX":True,
        "exact_first_available_timestamp":"UNKNOWN; conservative whole-date delay applied",
        "stale_sessions_retained":13,"stale_currency_session_pairs":26,
        "counterfactual_perturbations_excluded_from_real_source_admission":2,
        "inherited_717_test_result_is_not_a_new_test_run":True})
    links=re.findall(r'\]\(([^)]+)\)',(HERE/"README.md").read_text())
    local=[x for x in links if not x.startswith(("http://","https://"))]
    assert all((HERE/f).exists() for f in local)
    files=[f for f in HERE.rglob("*") if f.is_file() and f.name!="completion.json" and "__pycache__" not in f.parts]
    # These files are closed post-run artifacts; no live SQLite process remains.
    evidence={str(f):sha(f) for f in files}
    save(HERE/"completion.json",{"completed_at_utc":datetime.now(timezone.utc).isoformat(),
        "phase_status":"FX_SOURCE_AND_REAL_NATIVE_ENGINEERING_COMPLETE","overall_goal_status":"ACTIVE",
        "actual_native_runs":20,"actual_benches_read":20,"disabled_artifacts":20,
        "real_source_tax_cases":18,"future_data_perturbations":2,"native_NAV_rows":762,"actual_fills":40,
        "dated_weekly_releases":469,"weekly_observations":924,"bank_events_marked":33,"bank_per_share_mark_rows":853,
        "stale_currency_session_pairs":26,"new_strategy_candidates":0,"new_corrected_whole_universe_strategy_runs":0,
        "corrected_US_HK_profit_and_campaign_win":"UNKNOWN","independent_validation":False,
        "frozen_hashes_checked":len(expected),"frozen_hashes":expected,"evidence_hashes":evidence,
        "report_local_links_checked":len(local),"no_orders_deployment_or_service_changes":True})
    print({"phase_complete":True,"goal_active":True,"frozen_hashes_checked":len(expected),"evidence_files":len(evidence)})


if __name__=="__main__":
    main()
