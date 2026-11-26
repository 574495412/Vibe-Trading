"""Inspect completed native accounts/actual benches;preserve incomplete outcomes."""
from pathlib import Path
from fractions import Fraction
import os,json,sqlite3
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha

def main():
 out=HERE/'runtime/accounts_v1';protocol=read(HERE/'protocol.json');completion=read(out/'completion.json');rows=read(out/'accounts.json');audits=read(out/'per_account_audits.json')
 assert completion['attempts']==len(rows)==8 and not completion['source_drift']
 assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
 parent=read(HERE.parent/'clenow_portfolio_native_20261112_v1/results.json');old={(a['policy'],a['cost']):a for a in parent['accounts']}
 checks=[];annual=[];entitlements=[];failed=[]
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
  for a in audits:
   run=Path(a['run_dir']);art=run/'artifacts';cfg=read(run/'config.json');assert a['complete'] and a['status']=='ok' and read(run/'state.json')['status']=='success'
   bench=db.execute('SELECT run_dir,bench_type,annual_return,max_drawdown,sharpe FROM bench_history WHERE artifact_id=?',(a['artifact_id'],)).fetchall();assert len(bench)==1 and bench[0][0]==str(run) and bench[0][1]=='initial'
   assert abs(bench[0][2]-a['native_annual_return'])<2e-6 and abs(bench[0][3]-a['max_drawdown'])<2e-6 and abs(bench[0][4]-a['sharpe'])<2e-6
   assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
   provenance=read(run/'research_provenance.json')
   for f,k in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]:assert sha(run/f)==provenance[k]
   assert cfg['initial_cash']==10000 and cfg['evaluation_start_date']=='2023-04-03' and cfg['end_date']=='2026-09-30' and cfg['leverage']==1 and cfg['us_cash_account'] and cfg['us_whole_shares']
   assert cfg['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'
   assert not any(e['kind'] in {'dividend','cash_dividend'} for e in cfg['us_corporate_actions'])
   assert a['max_target_error']<1e-10 and a['max_cash_error']<1e-5 and a['max_nav_error']<1e-5
   eq=pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True);positions=pd.read_csv(art/'positions.csv',index_col=0,parse_dates=True)
   assert positions.iloc[-1].abs().max()<1e-10
   values=np.r_[10000,eq.equity.to_numpy()];cagr=float((values[-1]/10000)**(365.25/(eq.index[-1]-eq.index[0]).days)-1);dd=float((values/np.maximum.accumulate(values)-1).min())
   assert abs(cagr-a['calendar_cagr'])<1e-12 and abs(dd-a['max_drawdown'])<1e-12
   a.update(meets_50_25=cagr>=.5 and dd>=-.25,actual_sqlite_initial_bench=True,all_cash_dividends_excluded=True)
   records=read(run/'independent_selection_audit.json')
   if a['policy'] in {'baseline','full_control'}:
    previous=Path(old[a['policy'],a['cost']]['run_dir'])/'artifacts'
    for name in ['equity.csv','positions.csv','target_positions.csv']:
     pd.testing.assert_frame_equal(pd.read_csv(art/name,index_col=0,parse_dates=True,float_precision='round_trip'),pd.read_csv(previous/name,index_col=0,parse_dates=True,float_precision='round_trip'),check_exact=True)
    checks.append(dict(policy=a['policy'],cost=a['cost'],new_run_dir=str(run),old_run_dir=str(previous.parent),equity_positions_targets_exact_equal=True))
   else:
    assert len(records)==183 and a['elective_replacements'] is None
    assert all(r['source_calendar_and_weights_verified'] and r['gross_target']<=1+1e-12 for r in records)
    assert sum(not r['market_entry_allowed'] for r in records)==(13 if a['policy']=='weekly_source' else 0)
    items=[e for e in read(art/'stock_merger_cil_entitlements.json') if e['symbol']=='PXD.US'];assert len(items)==1;e=items[0]
    assert e['completion_available_at']=='2024-05-03T13:04:23+00:00' and e['completion_availability_basis']=='sec_acceptance_exact'
    q=Fraction(e['parent_quantity']*11617,5000);whole=q.numerator//q.denominator;fraction=q-whole
    assert e['whole_child_quantity']==whole and e['fractional_share_equivalent']==float(fraction)
    assert e['spendable_cash']==e['scenario_mark']==0 and e['actual_cash_amount'] is e['payment_date'] is None
    assert not e['broker_delivery_certified'] and not e['historical_source_vintage_certified']
    fills=[json.loads(line) for line in (art/'fills.jsonl').read_text().splitlines()]
    delivered=[f for f in fills if f['symbol']=='XOM.US' and f['reason']=='modeled_delivered_share_sale' and f['timestamp'][:10]=='2024-05-06']
    assert sum(-f['signed_quantity'] for f in delivered)==whole
    entitlements.append(dict(policy=a['policy'],cost=a['cost'],parent_quantity=e['parent_quantity'],whole_child_quantity=whole,fractional_share_equivalent=float(fraction),modeled_child_sale_next_observed_open=True,unpaid_fraction_spendable_cash=0,independent_integer_entitlement_verified=True))
   for year,part in eq.groupby(eq.index.year):
    history=eq.loc[eq.index<part.index[0]];seed=float(history.equity.iloc[-1]) if len(history) else 10000
    annual.append(dict(policy=a['policy'],cost=a['cost'],year=int(year),partial_year=year in [2023,2026],actual_period_return=float(part.equity.iloc[-1]/seed-1)))
  for a in rows:
   if a['status']=='ok':continue
   run=Path(a['run_dir']);receipt=read(run/'backtest_tool_receipt.json');assert read(run/'state.json')['status'] in {'failed','failure'} and receipt['bench_record']['status']=='skipped'
   assert db.execute('SELECT COUNT(*) FROM bench_history WHERE artifact_id=?',(a['artifact_id'],)).fetchone()[0]==0
   lines=(receipt.get('stderr','')+'\n'+receipt.get('stdout','')).splitlines();error=next((s for s in reversed(lines) if s.startswith(('ValueError:','RuntimeError:','AssertionError:'))),str(a.get('error')))
   failed.append(dict(**a,return_evidence='UNKNOWN',calendar_cagr=None,max_drawdown=None,failure_reason=error))
  assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==len(audits)==completion['tool_success']
 assert len(checks)==4 and len(failed)+len(audits)==8
 os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.strategy_store._shared import get_store
 from src.tools.sdm_status_tool import SdmStatusTool
 assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
 disabled=[]
 for f in read(out/'factor_registration.json')['factors']:
  response=json.loads(SdmStatusTool().execute(action='disable',artifact_id=f['artifact_id'],reason='Complete portfolio diagnostic,old raw factor rejection retained;no promotion'))
  assert response['status']=='ok';disabled.append(response)
 save(out/'factor_disable_receipts.json',disabled)
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
  statuses=db.execute('SELECT id,type,status,disabled_at FROM artifacts').fetchall();assert len(statuses)==9 and all(r[2]=='disabled' and r[3] for r in statuses)
 predictive=[dict(factor=r['factor'],ic_mean=r['ic_mean'],ir=r['ir'],positive_ratio=r['ic_positive_ratio'],passed=r['ic_mean']>=.03 and r['ir']>=.5 and r['ic_positive_ratio']>=.55) for r in read(HERE/'screen_summary.json')['diagnostic_results'] if r['split']=='all']
 by={(a['policy'],a['cost']):a for a in audits};comparisons=[]
 for cost in ['standard','stress']:
  for policy,control in [('weekly_source','baseline'),('weekly_no_gate','baseline'),('weekly_source','weekly_no_gate'),('weekly_source','full_control')]:
   if (policy,cost) not in by or (control,cost) not in by:continue
   a=by[policy,cost];b=by[control,cost];comparisons.append(dict(policy=policy,control=control,cost=cost,calendar_cagr_delta=a['calendar_cagr']-b['calendar_cagr'],drawdown_delta=a['max_drawdown']-b['max_drawdown'],fees_delta=a['fees']-b['fees']))
 save(HERE/'results.json',dict(native_attempts=8,actual_successful_native_accounts=len(audits),actual_initial_bench_rows=len(audits),accounts=audits,failed_accounts=failed,matched_baseline_checks=checks,annual_blocks=annual,source_comparisons=comparisons,pxd_entitlement_checks=entitlements,predictive_gates=predictive,new_factor_analysis_calls=0,reused_native_factor_analysis_calls=3,new_factor_discovery=False,prior_factor_rejection_unchanged=True,goal_complete=False,goal_target=protocol['user_target'],selected_new_candidate=next((a['key'] for a in audits if a['horizon']=='weekly' and a['cost']=='standard' and a['meets_50_25']),None),research_promotion=False,isolated_artifacts_disabled=9,single_material_input_admitted='PXD.US2024-05-03',unpaid_fractional_cash_realization_unknown=True,stock_delivery_and_publication_vintage_uncertified=True,old_failure_records_unchanged=True,orders_submitted=0,services_changed=0,new_market_requests=0,new_dividend_requests=0,independent_oos=False,production_eligible=False))
 for a in audits:print(a['policy'],a['cost'],f"CAGR{a['calendar_cagr']:.4%} DD{a['max_drawdown']:.4%}",flush=True)
 for a in failed:print('INCOMPLETE',a['policy'],a['cost'],a['failure_reason'],flush=True)
if __name__=='__main__':main()
