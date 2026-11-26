"""Verify completed native accounts and the user's explicit historical target."""
from pathlib import Path
import json,sqlite3
import numpy as np
import pandas as pd
from common import HERE,read,save,sha


def main():
    p=read(HERE/'protocol.json');folder=HERE/'runtime/accounts_recent_v1'
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    rows=read(folder/'accounts.json');audits=read(folder/'per_account_audits.json')
    assert len(rows)==len(audits)==8 and all(a['status']=='ok' for a in rows)
    assert read(folder/'completion.json')['tool_success']==8
    prep=read(HERE/'runtime/inputs_recent/prepared.json')['markets']['US']
    budget=pd.read_csv(prep['budget_path'],index_col='execution',float_precision='round_trip')
    legacy=read(HERE/'runtime/inputs_recent/legacy_accounts.json')
    checks=[];annual=[];comparison=[];paths={}
    with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8
        for a in audits:
            run=Path(a['run_dir']);art=run/'artifacts';cfg=read(run/'config.json');provenance=read(run/'research_provenance.json')
            assert a['complete'] and a['bench_rows']==1 and read(run/'state.json')['status']=='success'
            receipt=read(run/'backtest_tool_receipt.json');assert receipt['status']=='ok' and receipt['bench_record']['status']=='recorded'
            bench=db.execute('SELECT run_dir,annual_return,max_drawdown,sharpe FROM bench_history WHERE artifact_id=?',(a['artifact_id'],)).fetchall()
            assert len(bench)==1 and bench[0][0]==str(run)
            for measured,stored in [(a['native_annual_return'],bench[0][1]),(a['max_drawdown'],bench[0][2]),(a['sharpe'],bench[0][3])]:assert abs(measured-stored)<2e-6
            for file,key in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]:assert sha(run/file)==provenance[key]
            assert cfg['initial_cash']==10000 and cfg['evaluation_start_date']=='2023-04-03' and cfg['end_date']=='2026-09-30'
            assert cfg['leverage']==1 and cfg['us_cash_account'] and cfg['us_whole_shares']
            assert cfg['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'
            assert not any(e['kind']=='dividend' for e in cfg['us_corporate_actions'])
            actions=read(art/'corporate_action_journal.json');assert not any(e['kind']=='dividend' for e in actions)
            assert a['max_nav_error']<1e-5 and a['max_cash_error']<1e-5 and a['max_target_error']<1e-10
            equity=pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True)
            positions=pd.read_csv(art/'positions.csv',index_col=0,parse_dates=True)
            assert float(positions.iloc[-1].abs().max())<1e-10
            value=np.r_[10000,equity.equity.to_numpy()]
            cagr=float((value[-1]/value[0])**(365.25/(equity.index[-1]-equity.index[0]).days)-1)
            dd=float((value/np.maximum.accumulate(value)-1).min())
            assert abs(cagr-a['calendar_cagr'])<1e-12 and abs(dd-a['max_drawdown'])<1e-12
            fills=[json.loads(x) for x in (art/'fills.jsonl').read_text().splitlines()]
            assert not any(f['reason']=='end_of_backtest' and f['timestamp'][:10]<'2026-09-30' for f in fills)
            if a['policy']!='benchmark':
                previous=next(b for b in legacy if b['policy']==a['policy'] and b['cost']==a['cost'])
                oldrun=Path(previous['run_dir']);oldcfg=read(oldrun/'config.json')
                assert sha(run/'code/signal_engine.py')==sha(oldrun/'code/signal_engine.py')
                assert sha(run/'data_bridge.yaml')==sha(oldrun/'data_bridge.yaml')
                assert cfg['us_corporate_actions']==[e for e in oldcfg['us_corporate_actions'] if e['kind']!='dividend']
                excluded={'artifact_id','research_account_return_basis','us_corporate_actions'}
                assert {k:v for k,v in cfg.items() if k not in excluded}=={k:v for k,v in oldcfg.items() if k not in excluded}
                with sqlite3.connect((oldrun.parent.parent/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as olddb:
                    oldbench=olddb.execute('SELECT run_dir,max_drawdown FROM bench_history WHERE artifact_id=?',(previous['artifact_id'],)).fetchall()
                    assert len(oldbench)==1 and oldbench[0][0]==str(oldrun) and abs(oldbench[0][1]-previous['max_drawdown'])<2e-6
                checks.append(dict(key=a['key'],legacy_run=str(oldrun),identical_signal_code=True,identical_bridge=True,
                    unchanged_non_cash_events=True,unchanged_other_config=True,legacy_bench_verified=True))
                comparison.append(dict(policy=a['policy'],cost=a['cost'],legacy_CAGR=previous['calendar_cagr'],no_dividend_CAGR=cagr,
                    legacy_drawdown=previous['max_drawdown'],no_dividend_drawdown=dd,
                    interpretation='Difference includes later funding,whole-share fills and holdings path;not a simple dividend cash sum'))
            target=pd.read_csv(art/'target_positions.csv',index_col=0)
            for execution in budget.index:
                expected=1. if a['policy'] in ('full','benchmark') else float(budget.at[execution,a['policy']])
                assert abs(float(target.loc[execution].sum())-expected)<1e-12
            monthly=equity.equity.resample('ME').last();monthly_returns=monthly.pct_change(fill_method=None);monthly_returns.iloc[0]=monthly.iloc[0]/10000-1
            rolling12=(1+monthly_returns).rolling(12,min_periods=12).apply(np.prod,raw=True)-1
            a.update(meets_25_25=cagr>=.25 and dd>=-.25,worst_observed_rolling12month_return=float(rolling12.min()),
                no_intermediate_capital_reset=True,all_cash_dividends_excluded=True,actual_bench_readback=True)
            for year,part in equity.groupby(equity.index.year):
                previous=equity.loc[equity.index<part.index[0]];seed=float(previous.equity.iloc[-1]) if len(previous) else 10000
                annual.append(dict(key=a['key'],policy=a['policy'],cost=a['cost'],year=int(year),start=str(part.index[0].date()),end=str(part.index[-1].date()),
                    actual_period_return=float(part.equity.iloc[-1]/seed-1),partial_year=int(year) in (2023,2026)))
            paths.setdefault(tuple(sha(art/name) for name in ['equity.csv','fills.jsonl','positions.csv','target_positions.csv']),[]).append(a['key'])
    primary=next(a for a in audits if a['policy']=='adaptive' and a['cost']=='standard')
    stress=next(a for a in audits if a['policy']=='adaptive' and a['cost']=='stress')
    acceptance=dict(return_target='Calendar CAGR>=25%',drawdown_target='Maximum peak-to-trough loss<=25%',
        market_scope='任一市场先形成达标策略即可',scope_source='Explicit user clarification after initial US outcomes were reported',
        qualifying_market='US',qualifying_window='2023-04-03 to2026-09-30',return_basis=p['return_basis'],
        primary_passed=primary['meets_25_25'],doubled_cost_passed=stress['meets_25_25'],
        no_future_performance_claim=True,no_independent_OOS_claim=True,no_paper_or_live_execution_claim=True)
    save(HERE/'user_acceptance.json',acceptance)
    save(HERE/'results.json',dict(native_attempts=8,actual_successful_native_accounts=8,actual_initial_bench_rows=8,accounts=audits,
        primary=primary,stress=stress,user_target=p['user_target'],acceptance=acceptance,matched_legacy_checks=checks,
        legacy_comparisons=comparison,annual_blocks=annual,distinct_financial_paths=len(paths),
        causal_budget_scalar_checks=read(HERE/'runtime/inputs_recent/budget_verification.json'),
        new_factor_analysis_calls=0,new_market_requests=0,new_dividend_requests=0,new_event_requests=0,new_source_requests=0,
        independent_oos=False,production_eligible=False,orders_submitted=0,services_changed=0))
    print('VERIFIED8native benches;6exact signal/bridge/config comparisons;primary25/25',primary['meets_25_25'],'stress',stress['meets_25_25'])
    for a in audits:print(a['policy'],a['cost'],f"CAGR{a['calendar_cagr']:.4%} DD{a['max_drawdown']:.4%}")


if __name__=='__main__':main()
