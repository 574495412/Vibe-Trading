"""Summarize actual failed native diagnostics and retained account contract."""
from datetime import datetime,timezone
from pathlib import Path
import json,sqlite3
from common import HERE,ROOT,read,save,sha

def main():
 assert not(HERE/'results.json').exists()
 p=read(HERE/'protocol.json');screen=read(HERE/'screen_results.json');ind=read(HERE/'independent_score_verification.json');diag=read(HERE/'independent_diagnostic_verification.json');compat=read(HERE/'actual_default_legacy_compatibility.json')
 assert screen['actual_factor_analysis_calls']==36 and screen['actual_primary_Registry_calls']==621 and not screen['actual_Registry_errors']
 assert all(not s['conditional_account_admission']for s in screen['states'].values())
 assert all(not s['predictive_gate']and s['coverage']['primary5']['passed']for s in screen['states'].values())
 assert ind['finite_score_cells']==300706 and ind['source_support_cells']==307395
 assert all(v==0 for v in ind['maximum_score_errors'].values())
 assert diag['actual_FA_calls']==36 and diag['independent_SciPy_IC_rows']==2604 and diag['group_index_cells']==13020
 assert diag['verified_5session_labels']==85266 and compat['original_default_and_old_optins_preserved']
 prefix=read(HERE/'runtime/prefix_checks.json');assert prefix['future_and_truncation_exact']and prefix['actual_native_recomputations']==18
 snap=Path(diag['stores'][0]['snapshot'])
 with sqlite3.connect(snap.as_uri()+'?mode=ro&immutable=1',uri=True)as db:
  assert db.execute('select count(*)from bench_history').fetchone()[0]==0
  assert db.execute("select count(*)from artifacts where status='disabled'").fetchone()[0]==3
 original=read(p['inputs']['baseline_readback']['path'])['original14financial_files_exact']
 for path,digest in original.items():assert sha(path)==digest,path
 dedup=read(HERE/'runtime/deduplication.json');rejections=[]
 for name in p['factors']:
  rejections.append(dict(factor=name,all=screen['summaries'][name]['primary5']['raw']['all'],first=screen['summaries'][name]['primary5']['raw']['first_half'],second=screen['summaries'][name]['primary5']['raw']['second_half'],coverage=screen['states'][name]['coverage'],largest_cached_mean_abs_pearson=dedup['compared'][name][0],cached_peers_with_support=len(dedup['compared'][name]),cached_peers_skipped=len(dedup['skipped'][name]),decision='reject_predictive',account_calendar_cagr=None,account_max_drawdown=None))
 save(HERE/'results.json',dict(at=datetime.now(timezone.utc).isoformat(),native_FA_calls=36,new_Registry_definitions=0,primary_native_Registry_calls=621,causal_recompute_Registry_calls=18,compatibility_Registry_calls=compat['total_actual_Registry_calls'],source_DocReader_calls=7,code_tests_passed=39,source_support_cells=307395,independently_verified_factor_cells=300706,independent_IC_rows=2604,independent_group_index_cells=13020,native_accounts=0,actual_SQLite_benches=0,isolated_factors_disabled=3,candidates=rejections,original14financial_files_exact=original,all_old_failures_preserved=True,conditional_accounts_unstarted=True,funded_CAGR=None,funded_max_drawdown=None,primary_gate_failed=True,secondary_horizon_cannot_rescue=True,new_market_SEC_news_action_requests=0,new_direct_source_HTTP=0,web_metadata_lookups=1,orders=0,services_changed=False,goal_complete=False,independent_OOS=False,production_eligible=False))
 print('CONDITIONAL_REJECTED',3,36,0,flush=True)

if __name__=='__main__':main()
