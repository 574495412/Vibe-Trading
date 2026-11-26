"""Read-only consolidation of completed native macro/news evidence,no accounts."""
from pathlib import Path
import hashlib,json,sqlite3
HERE=Path(__file__).resolve().parent
STUDIES=['macro_news_native_20261112_v1','bls_macro_state_repair_native_20261112_v1','macro_response_native_20261112_v1','company_news_daily_native_20261112_v1']
LABELS={'fomc':'FOMC event rule','inflation_cap':'Inflation exposure cap','stagflation_cap':'Stagflation exposure cap','stagflation_style':'Stagflation style blend','lowvol_static':'Static low-volatility control','macro_response':'Completed macro-response blend','recent_control':'Recent-price control','lagged_control':'Lagged-price control','coverage':'Literal-name low-coverage blend','tone':'Literal-name document-tone blend','mixed':'Coverage and tone blend'}
def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 rows=[];evidence={};counts=[]
 for study in STUDIES:
  folder=HERE.parent/study;path=folder/'results.json';result=load(path);evidence[str(path)]=sha(path)
  n=0;baseline={a['cost']:a for a in result['accounts'] if a['policy']=='baseline'}
  for a in result['accounts']:
   run=Path(a['run_dir']);db_path=run.parents[1]/'strategy_store.db'
   with sqlite3.connect(db_path.as_uri()+'?mode=ro',uri=True) as db:
    bench=db.execute('SELECT run_dir,bench_type,annual_return,max_drawdown FROM bench_history WHERE artifact_id=?',(a['artifact_id'],)).fetchall()
    assert len(bench)==1 and bench[0][0]==str(run) and bench[0][1]=='initial'
    assert abs(bench[0][2]-a['native_annual_return'])<2e-6 and abs(bench[0][3]-a['max_drawdown'])<2e-6
   assert load(run/'state.json')['status']=='success'
   assert load(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
   cfg=load(run/'config.json');assert cfg['initial_cash']==10000 and cfg['evaluation_start_date']=='2023-04-03' and cfg['end_date']=='2026-09-30'
   assert cfg['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'
   n+=1
   if a['policy']!='baseline':rows.append(dict(study=study,policy=a['policy'],label=LABELS[a['policy']],cost=a['cost'],calendar_cagr=a['calendar_cagr'],max_drawdown=a['max_drawdown'],cagr_delta_vs_matched_adaptive_baseline=a['calendar_cagr']-baseline[a['cost']]['calendar_cagr'],meets_50_25=a['calendar_cagr']>=.5 and a['max_drawdown']>=-.25,run_dir=str(run),artifact_id=a['artifact_id']))
  assert n==result['actual_successful_native_accounts']==result['actual_initial_bench_rows'];counts.append(dict(study=study,native_accounts=n,initial_benches=n))
 assert sum(x['native_accounts'] for x in counts)==30 and len(rows)==22 and not any(r['meets_50_25'] for r in rows)
 report=dict(studies=counts,total_existing_native_accounts=30,total_existing_initial_benches=30,distinct_candidate_and_ablation_policies=11,new_native_runs_by_this_report=0,rows=rows,baseline=dict(calendar_cagr=.343956956520882,max_drawdown=-.19977213086955625),goal_complete=False,independent_oos=False,production_eligible=False,source_limitations=['Macro publication plus processing clocks are assumptions,not certified historical first-seen','CPI/U3 original release values are not actual-minus-consensus surprises','Daily news namesets and document tone are not complete semantic issuer news','41of42 source days admitted;missing2025-06-29 uses the frozen baseline fallback','No postdated LLM/FinBERT predictions treated as historical real-time signals'],evidence=evidence,orders_submitted=0,services_changed=0)
 (HERE/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
 lines=['# Native macro and news research checkpoint','','The requested macro/event/news mechanisms are integrated and tested;none meets50% net calendar CAGR with drawdown<=25%. This report reads completed native research;it creates no new account or bench.','','Matched contract:2023-04-03 to2026-09-30,USD10000,fixed2022US495cohort,no leverage,all funded cash dividends excluded,original whole-share cash settlement and standard/stress costs. Adaptive baseline34.40%CAGR/19.98%drawdown.','', '| Frozen policy | Standard net CAGR | Drawdown | Stress net CAGR | Drawdown |','|---|---:|---:|---:|---:|']
 for a in rows:
  if a['cost']!='standard':continue
  b=next(r for r in rows if r['study']==a['study'] and r['policy']==a['policy'] and r['cost']=='stress')
  lines.append(f"| {a['label']} | {a['calendar_cagr']:.2%} | {-a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {-b['max_drawdown']:.2%} |")
 lines += ['', '30 completed native accounts and actual initial benches include8 repeated baseline controls and22 candidate/ablation accounts across4 studies. All11 policies fail the target. FOMC improves the adaptive baseline by0.82 percentage points of CAGR;this small observed-window difference does not prove independent alpha. Macro-response is a stock-price reaction after known publications,not a macro surprise. News tone is whole-document tone from literal-name matching.','','Unknowns:uncertified historical first-seen,missing one news source day,imperfect issuer matching and no independently held-out history. Analyst consensus surprise and historically admissible semantic model inputs remain separate unfinished hypotheses. Preserve frozen failures;do not tune them into apparent success.','', 'Evidence: [summary.json](summary.json) links all completed account directories and checks actual success,SQLite initial bench and matched contract.']
 (HERE/'README.md').write_text('\n'.join(lines)+'\n')
 print('VERIFIED_MACRO_NEWS_SUMMARY',len(rows),'candidate/ablation accounts,30 actual native benches;goal incomplete')
if __name__=='__main__':main()
