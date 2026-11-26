"""Read actual native benches/accounts; reconcile controls and frozen target."""
from pathlib import Path
import os
import sqlite3
import json
import yaml
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha

def main():
    protocol=read(HERE/'protocol.json');out=HERE/'runtime/accounts_v1'
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    completion=read(out/'completion.json');rows=read(out/'accounts.json');audits=read(out/'per_account_audits.json')
    assert completion['attempts']==8 and len(rows)==8
    parent=read(HERE.parent/'us_risk_budget_price_return_native_20261111_v1/results.json')
    old={a['cost']:a for a in parent['accounts'] if a['policy']=='adaptive'}
    checks=[];annual=[];bench_count=0
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        for a in audits:
            run=Path(a['run_dir']);art=run/'artifacts';cfg=read(run/'config.json');state=read(run/'state.json')
            assert a['complete'] and a['status']=='ok' and state['status']=='success'
            b=db.execute('SELECT run_dir,bench_type,annual_return,max_drawdown,sharpe FROM bench_history WHERE artifact_id=?',(a['artifact_id'],)).fetchall()
            assert len(b)==1 and b[0][0]==str(run) and b[0][1]=='initial';bench_count+=1
            assert abs(b[0][2]-a['native_annual_return'])<2e-6 and abs(b[0][3]-a['max_drawdown'])<2e-6 and abs(b[0][4]-a['sharpe'])<2e-6
            assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
            provenance=read(run/'research_provenance.json')
            for f,k in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]:assert sha(run/f)==provenance[k]
            assert cfg['initial_cash']==10000 and cfg['evaluation_start_date']=='2023-04-03' and cfg['end_date']=='2026-09-30'
            assert cfg['leverage']==1 and cfg['us_cash_account'] and cfg['us_whole_shares']
            assert cfg['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'
            assert not any(e['kind'] in {'dividend','cash_dividend'} for e in cfg['us_corporate_actions'])
            assert not any(e['kind'] in {'dividend','cash_dividend'} for e in read(art/'corporate_action_journal.json'))
            assert a['max_target_error']<1e-10 and a['max_cash_error']<1e-5 and a['max_nav_error']<1e-5
            equity=pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True)
            positions=pd.read_csv(art/'positions.csv',index_col=0,parse_dates=True)
            assert positions.iloc[-1].abs().max()<1e-10
            values=np.r_[10000,equity.equity.to_numpy()]
            cagr=float((values[-1]/10000)**(365.25/(equity.index[-1]-equity.index[0]).days)-1)
            dd=float((values/np.maximum.accumulate(values)-1).min())
            assert abs(cagr-a['calendar_cagr'])<1e-12 and abs(dd-a['max_drawdown'])<1e-12
            a.update(meets_50_25=cagr>=.5 and dd>=-.25,actual_sqlite_initial_bench=True,all_cash_dividends_excluded=True)
            if a['policy']=='baseline':
                previous=Path(old[a['cost']]['run_dir'])/'artifacts'
                for name in ['equity.csv','positions.csv','target_positions.csv']:
                    observed=pd.read_csv(art/name,index_col=0,parse_dates=True,float_precision='round_trip')
                    expected=pd.read_csv(previous/name,index_col=0,parse_dates=True,float_precision='round_trip')
                    pd.testing.assert_frame_equal(observed,expected,check_exact=True)
                checks.append(dict(cost=a['cost'],new_run_dir=str(run),old_run_dir=str(previous.parent),equity_positions_targets_exact_equal=True))
            for year,part in equity.groupby(equity.index.year):
                history=equity.loc[equity.index<part.index[0]];seed=float(history.equity.iloc[-1]) if len(history) else 10000
                annual.append(dict(policy=a['policy'],cost=a['cost'],year=int(year),partial_year=year in [2023,2026],actual_period_return=float(part.equity.iloc[-1]/seed-1)))
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==bench_count
    assert len(audits)==completion['tool_success']==bench_count==8
    original=read(HERE.parent/'us_insider_patterns_native_20261112_v1/results.json')
    previous={(a['policy'],a['cost']):a for a in original['accounts']}
    control_checks=[];bdx_checks=[]
    for a in audits:
        art=Path(a['run_dir'])/'artifacts';key=a['policy'],a['cost']
        if key in previous:
            prior=Path(previous[key]['run_dir'])/'artifacts'
            for name in ['equity.csv','positions.csv','target_positions.csv']:
                pd.testing.assert_frame_equal(pd.read_csv(art/name,index_col=0,parse_dates=True,float_precision='round_trip'),pd.read_csv(prior/name,index_col=0,parse_dates=True,float_precision='round_trip'),check_exact=True)
            assert (art/'fills.jsonl').read_bytes()==(prior/'fills.jsonl').read_bytes()
            for name in ['cash_account_journal.json','cash_receivables.json','corporate_action_journal.json']:
                assert read(art/name)==read(prior/name),name
            control_checks.append(dict(policy=a['policy'],cost=a['cost'],new_run=a['run_dir'],old_run=previous[key]['run_dir'],equity_positions_targets_fills_cash_claims_actions_exact=True))
        events=[e for e in read(art/'corporate_action_journal.json') if e.get('us_stock_distribution_cil_contract')]
        if a['policy']=='pattern_source':
            assert len(events)==1
            event=events[0];claim=event['stock_distribution_entitlement']
            positions=pd.read_csv(art/'positions.csv',index_col=0,parse_dates=True,float_precision='round_trip')
            # positions.csv contains NAVweights,not share counts. Establish
            # entitlement shares from actual pre-ex fills,then reconcile weights.
            all_actions=read(art/'corporate_action_journal.json')
            assert not any(e['symbol']=='BDX.US' and e['processed_session']<'2026-02-10' for e in all_actions)
            fills=[json.loads(line) for line in (art/'fills.jsonl').read_text().splitlines()]
            before=sum(f['signed_quantity'] for f in fills if f['symbol']=='BDX.US' and f['timestamp'][:10]<'2026-02-10')
            equity=pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True,float_precision='round_trip')
            sources=yaml.safe_load((Path(a['run_dir'])/'data_bridge.yaml').read_text())['sources']
            source=next(e for e in sources if e['symbol']=='BDX.US');quotes=pd.read_csv(source['path'],index_col=0,parse_dates=True,float_precision='round_trip')
            for day in ['2026-02-09','2026-02-10']:
                assert abs(positions.at[pd.Timestamp(day),'BDX.US']*equity.at[pd.Timestamp(day),'equity']/quotes.at[pd.Timestamp(day),'close']-before)<1e-8

            assert before==event['held_size']==claim['parent_quantity']==claim['parent_quantity_after']
            assert claim['parent_retained'] and claim['whole_child_quantity']==0 and claim['scenario_mark']==0 and claim['spendable_cash']==0
            assert claim['actual_cash_amount'] is claim['payment_date'] is None and not claim['payment_verified'] and not claim['broker_delivery_certified']
            assert read(art/'stock_distribution_cil_entitlements.json')==[claim]
            bdx_checks.append(dict(cost=a['cost'],parent_quantity=before,fractional_numerator=claim['fractional_numerator'],fractional_denominator=claim['fractional_denominator'],whole_child_quantity=0,unknown_fractional_proceeds_locked=True,native_completed_run=a['run_dir']))
        else:assert not events
    assert len(control_checks)==6 and len(bdx_checks)==2

    # Only research clones in this isolated store are disabled through the
    # native lifecycle API. Registry implementations remain research-stage.
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
    lifecycle=[]
    for factor in read(out/'factor_registration.json')['factors']:
        response=json.loads(SdmStatusTool().execute(action='disable',artifact_id=factor['artifact_id'],reason='Unchanged coded-P follow-up with BDXdistribution;isolated historical clone only'))
        assert response['status']=='ok';lifecycle.append(response)
    save(out/'factor_disable_receipts.json',lifecycle)
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        statuses=db.execute('SELECT id,type,status,disabled_at FROM artifacts').fetchall()
        assert len(statuses)==9 and all(r[2]=='disabled' and r[3] for r in statuses)
    screen=read(HERE/'screen_summary.json')['diagnostic_results'];predictive=[]
    for r in screen:
        if r['split']=='all':predictive.append(dict(factor=r['factor'],ic_mean=r['ic_mean'],ir=r['ir'],positive_ratio=r['ic_positive_ratio'],passed=r['ic_mean']>=.03 and r['ir']>=.5 and r['ic_positive_ratio']>=.55))
    comparisons=[];controls={a['cost']:a for a in audits if a['policy']=='baseline'}
    for a in audits:
        if a['policy']=='baseline':continue
        control=controls[a['cost']]
        comparisons.append(dict(policy=a['policy'],cost=a['cost'],calendar_cagr_delta=a['calendar_cagr']-control['calendar_cagr'],drawdown_delta=a['max_drawdown']-control['max_drawdown'],fees_delta=a['fees']-control['fees']))
    by={(a['policy'],a['cost']):a for a in audits}
    coverage_comparisons=[]
    for cost in ['standard','stress']:
        if ('pattern_source',cost) in by and ('all_buyers',cost) in by:
            a=by['pattern_source',cost];b=by['all_buyers',cost]
            coverage_comparisons.append(dict(cost=cost,source_calendar_cagr=a['calendar_cagr'],all_buyers_calendar_cagr=b['calendar_cagr'],calendar_cagr_delta=a['calendar_cagr']-b['calendar_cagr'],drawdown_delta=a['max_drawdown']-b['max_drawdown']))
    failed=[r for r in rows if r['status']!='ok']
    save(HERE/'results.json',dict(native_attempts=len(rows),actual_successful_native_accounts=len(audits),actual_initial_bench_rows=bench_count,accounts=audits,failed_accounts=failed,
        matched_baseline_checks=checks,prior_six_complete_financial_paths_exact=control_checks,BDX_entitlement_checks=bdx_checks,old_two_UNKNOWN_retained=True,new_factor_diagnostics=0,reused_unique_factor_diagnostics=15,source_coverage_comparisons=coverage_comparisons,prior_failures_retained=True,exact_paper_replication=False,annual_blocks=annual,comparisons=comparisons,predictive_gates=predictive,goal_complete=False,
        goal_target=protocol['user_target'],selected_new_candidate=next((a['key'] for a in audits if a['policy'] in {'pattern_source','blend'} and a['cost']=='standard' and a['meets_50_25']),None),research_promotion=False,input_verification=read(HERE/'screen_summary.json')['input_verification'],isolated_artifacts_disabled=len(statuses),
        old_failure_records_unchanged=True,new_market_requests=0,new_dividend_requests=0,new_event_requests=0,orders_submitted=0,services_changed=0,independent_oos=False,production_eligible=False))
    for a in audits:print(a['policy'],a['cost'],f"CAGR{a['calendar_cagr']:.4%} DD{a['max_drawdown']:.4%}",flush=True)

if __name__=='__main__':main()
