"""Inspect completed native accounts,bench rows,actual fills and controls."""
import json
import os
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from common import HERE, read, save, sha


def main():
    out=HERE/'runtime/accounts_v1';completion=read(out/'completion.json')
    rows=read(out/'accounts.json');audits=read(out/'per_account_audits.json')
    assert completion['attempts']==len(rows)==10 and not completion['source_drift']
    old=read(HERE.parent/'us_risk_budget_price_return_native_20261111_v1/results.json')
    original={(a['policy'],a['cost']):a for a in old['accounts']}
    baselines=[];annual=[];bench_count=0
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        for a in audits:
            run=Path(a['run_dir']);art=run/'artifacts';cfg=read(run/'config.json')
            assert a['complete'] and read(run/'state.json')['status']=='success'
            assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
            b=db.execute('SELECT run_dir,bench_type,annual_return,max_drawdown,sharpe FROM bench_history WHERE artifact_id=?',(a['artifact_id'],)).fetchall()
            assert len(b)==1 and b[0][:2]==(str(run),'initial');bench_count+=1
            assert abs(b[0][2]-a['native_annual_return'])<2e-6 and abs(b[0][3]-a['max_drawdown'])<2e-6 and abs(b[0][4]-a['sharpe'])<2e-6
            assert cfg['initial_cash']==10000 and cfg['evaluation_start_date']=='2023-04-03' and cfg['end_date']=='2026-09-30'
            assert cfg['leverage']==1 and cfg['us_cash_account'] and cfg['us_whole_shares']
            assert cfg['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'
            assert not any(e['kind'] in {'dividend','cash_dividend'} for e in cfg['us_corporate_actions'])
            equity=pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True)
            positions=pd.read_csv(art/'positions.csv',index_col=0,parse_dates=True)
            assert str(equity.index[0].date())=='2023-04-03' and str(equity.index[-1].date())=='2026-09-30'
            assert positions.iloc[-1].abs().max()<1e-10
            values=np.r_[10000,equity.equity.to_numpy()]
            cagr=float((values[-1]/10000)**(365.25/(equity.index[-1]-equity.index[0]).days)-1)
            dd=float((values/np.maximum.accumulate(values)-1).min())
            assert abs(cagr-a['calendar_cagr'])<1e-12 and abs(dd-a['max_drawdown'])<1e-12
            a.update(meets_50_25=cagr>=.5 and dd>=-.25,actual_sqlite_initial_bench=True)
            if a['policy'] in {'baseline','full_control'}:
                prior=original['adaptive' if a['policy']=='baseline' else 'full',a['cost']]
                for name in ['equity.csv','positions.csv','target_positions.csv']:
                    observed=pd.read_csv(art/name,index_col=0,parse_dates=True,float_precision='round_trip')
                    expected=pd.read_csv(Path(prior['run_dir'])/'artifacts'/name,index_col=0,parse_dates=True,float_precision='round_trip')
                    pd.testing.assert_frame_equal(observed,expected,check_exact=True)
                baselines.append(dict(policy=a['policy'],cost=a['cost'],old_run_dir=prior['run_dir'],new_run_dir=str(run),equity_positions_targets_exact=True))
            for year,part in equity.groupby(equity.index.year):
                history=equity.loc[equity.index<part.index[0]];seed=float(history.equity.iloc[-1]) if len(history) else 10000
                annual.append(dict(policy=a['policy'],cost=a['cost'],year=int(year),partial_year=year in [2023,2026],actual_period_return=float(part.equity.iloc[-1]/seed-1)))
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==bench_count
    assert len(audits)==completion['tool_success']==bench_count
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
    lifecycle=[]
    for f in read(out/'factor_registration.json')['factors']:
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=f['artifact_id'],reason='Frozen source weekly rotation C;isolated historical clone only'))
        assert result['status']=='ok';lifecycle.append(result)
    save(out/'factor_disable_receipts.json',lifecycle)
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        statuses=db.execute('SELECT id,type,status,disabled_at FROM artifacts').fetchall()
        assert len(statuses)==12 and all(r[2]=='disabled' and r[3] for r in statuses)
    gates=[]
    for r in read(HERE/'runtime/inputs_recent/factor_receipts.json'):
        if r['split']!='all':continue
        x=r['result'];gates.append(dict(factor=r['factor'],ic_mean=x['ic_mean'],ir=x['ir'],positive_ratio=x['ic_positive_ratio'],passed=x['ic_mean']>=.03 and x['ir']>=.5 and x['ic_positive_ratio']>=.55))
    lookup={(a['policy'],a['cost']):a for a in audits};comparisons=[]
    for cost in ['standard','stress']:
        for policy,control in [('weekly_source','baseline'),('weekly_source','full_control'),('weekly_source','weekly_no_entry_dip'),('weekly_source','weekly_no_market_gate')]:
            if (policy,cost) not in lookup or (control,cost) not in lookup:continue
            a,c=lookup[policy,cost],lookup[control,cost]
            comparisons.append(dict(policy=policy,control=control,cost=cost,cagr_delta=a['calendar_cagr']-c['calendar_cagr'],drawdown_delta=a['max_drawdown']-c['max_drawdown'],fees_delta=a['fees']-c['fees']))
    for a in audits:
        if a['horizon']!='weekly':continue
        records=read(Path(a['run_dir'])/'independent_selection_audit.json')
        assert len(records)==183 and a['elective_replacements'] is None
        assert all(r['source_calendar_and_weights_verified'] and r['gross_target']<=1.+1e-12 for r in records)
        a['zero_target_weeks']=sum(r['gross_target']==0 for r in records)
        a['mean_weekly_target_gross']=float(np.mean([r['gross_target'] for r in records]))
        a['retained_top10_incumbent_states']=sum(len(r['held_top10_retained']) for r in records)
    candidates=[a for a in audits if a['policy'].startswith('weekly_') and a['cost']=='standard' and a['meets_50_25']]
    assert len(baselines)==4
    save(HERE/'results.json',dict(native_attempts=10,actual_successful_native_accounts=len(audits),actual_initial_bench_rows=bench_count,accounts=audits,failed_accounts=[r for r in rows if r['status']!='ok'],matched_baseline_checks=baselines,annual_blocks=annual,predictive_gates=gates,source_ablation_comparisons=comparisons,independent_arithmetic=read(HERE/'independent_verification.json'),screen=read(HERE/'screen_summary.json'),selected_new_candidate=candidates[0]['key'] if candidates else None,goal_complete=False,isolated_artifacts_disabled=len(statuses),source_rules_not_retuned=True,prior_failures_retained=True,unique_native_factor_analysis_calls=6,executed_native_factor_analysis_calls=12,source_c_not_certified_book_replication=True,independent_oos=False,production_eligible=False,orders_submitted=0,services_changed=0))
    for a in audits:print(a['policy'],a['cost'],f"CAGR{a['calendar_cagr']:.4%} DD{a['max_drawdown']:.4%}",flush=True)


if __name__=='__main__':main()
