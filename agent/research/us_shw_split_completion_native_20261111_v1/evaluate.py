"""Verify actual native ledger/bench evidence after the single event correction."""
from pathlib import Path
import json,sqlite3
import numpy as np
import pandas as pd
from common import HERE,STUDIES,read,save,sha

FINANCIAL=['equity.csv','fills.jsonl','trades.csv','positions.csv','target_positions.csv','cash_account_journal.json','corporate_action_journal.json','metrics.csv']


def main():
    p=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    previous=STUDIES/'us_coskewness_native_20261111_v1'
    accounts=[];parity=[];strategy_parity=[];split_checks=[];annual=[]
    for cohort,rules in p['cohorts'].items():
        folder=HERE/f'runtime/accounts_{cohort}_v1';rows=read(folder/'accounts.json');audits=read(folder/'per_account_audits.json')
        assert len(rows)==len(audits)==4 and all(a['status']=='ok' for a in rows)
        assert read(folder/'completion.json')['tool_success']==4
        full_refs=read(HERE/f'runtime/inputs_{cohort}/prior_full_accounts.json')
        old_attempts=read(previous/f'runtime/accounts_{cohort}_v1/accounts.json')
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==4
            for a in audits:
                run=Path(a['run_dir']);art=run/'artifacts';assert a['complete'] and read(run/'state.json')['status']=='success'
                bench=db.execute('SELECT run_dir,annual_return,max_drawdown FROM bench_history WHERE artifact_id=?',(a['artifact_id'],)).fetchall()
                assert len(bench)==1 and bench[0][0]==str(run)
                assert abs(bench[0][1]-a['native_annual_return'])<2e-6 and abs(bench[0][2]-a['max_drawdown'])<2e-6
                receipt=read(run/'backtest_tool_receipt.json');assert receipt['status']=='ok' and receipt['bench_record']['status']=='recorded'
                provenance=read(run/'research_provenance.json')
                for name,key in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]:assert sha(run/name)==provenance[key]
                cfg=read(run/'config.json');assert cfg['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'
                assert not any(e['kind']=='dividend' for e in cfg['us_corporate_actions'])
                assert a['max_nav_error']<1e-5 and a['max_cash_error']<1e-5 and a['max_target_error']<1e-10
                a.update(meets_25_25=a['calendar_cagr']>=.25 and a['max_drawdown']>=-.25)
                if a['policy']=='full':
                    old=next(x for x in full_refs if x['cost']==a['cost'])
                    for name in FINANCIAL:assert sha(art/name)==sha(Path(old['run_dir'])/'artifacts'/name),(a['key'],name)
                    assert not any(e['symbol']=='SHW.US' for e in read(art/'corporate_action_journal.json'))
                    parity.append(dict(key=a['key'],files_exact=FINANCIAL,no_SHW_entitlement_in_original_control=True))
                else:
                    old=next(x for x in old_attempts if x['policy']=='augmented' and x['cost']==a['cost'])
                    oldrun=Path(old['run_dir']);assert old['status']!='ok'
                    assert read(oldrun/'backtest_tool_receipt.json')['bench_record']['status']=='skipped'
                    assert sha(run/'code/signal_engine.py')==sha(oldrun/'code/signal_engine.py')
                    assert sha(run/'data_bridge.yaml')==sha(oldrun/'data_bridge.yaml')
                    oldcfg=read(oldrun/'config.json')
                    assert {k:v for k,v in cfg.items() if k not in ('artifact_id','us_corporate_actions')}=={k:v for k,v in oldcfg.items() if k not in ('artifact_id','us_corporate_actions')}
                    events=[(x,y) for x,y in zip(oldcfg['us_corporate_actions'],cfg['us_corporate_actions'],strict=True) if x!=y]
                    assert len(events)==1 and events[0][1]['symbol']=='SHW.US' and events[0][1]['ratio']==3
                    strategy_parity.append(dict(key=a['key'],old_failure_run=str(oldrun),identical_signal_and_bridge=True,other_config_exact=True,event_changes=1))
                    fills=[json.loads(x) for x in (art/'fills.jsonl').read_text().splitlines()]
                    before=sum(f['signed_quantity'] for f in fills if f['symbol']=='SHW.US' and f['timestamp'][:10]<'2021-04-01')
                    actions=[e for e in read(art/'corporate_action_journal.json') if e['symbol']=='SHW.US' and e['date']=='2021-04-01']
                    assert len(actions)==1 and actions[0]['kind']=='split' and actions[0]['ratio']==3 and actions[0]['held_size']==before
                    assert before>0 and before==round(before) and 'fractional_size' not in actions[0]
                    post_record=[f for f in fills if f['symbol']=='SHW.US' and '2021-03-23'<f['timestamp'][:10]<'2021-04-01']
                    assert not post_record
                    split_checks.append(dict(key=a['key'],prior_whole_shares=before,modeled_post_split_shares=before*3,
                        processed_once=True,processed_session=actions[0]['processed_session'],no_fractional_cash=True,
                        no_SHW_orders_between_record_and_exdate=True,max_NAV_error=a['max_nav_error']))
                equity=pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True)
                if cohort=='continuous' and a['policy']=='augmented':
                    for year,part in equity.groupby(equity.index.year):
                        prior=equity.loc[equity.index<part.index[0]]
                        seed=float(prior.equity.iloc[-1]) if len(prior) else cfg['initial_cash']
                        path=np.r_[seed,part.equity.to_numpy()]
                        annual.append(dict(key=a['key'],cost=a['cost'],year=int(year),start=str(part.index[0].date()),end=str(part.index[-1].date()),
                            total_return=float(path[-1]/seed-1),within_year_max_drawdown=float((path/np.maximum.accumulate(path)-1).min())))
                    assert not any(json.loads(x)['reason']=='end_of_backtest' and json.loads(x)['timestamp'][:10]<'2026-09-30' for x in (art/'fills.jsonl').read_text().splitlines())
                accounts.append(a)
    target=next(a for a in accounts if a['cohort']=='continuous' and a['policy']=='augmented' and a['cost']=='standard')
    save(HERE/'results.json',dict(native_attempts=8,actual_successful_native_accounts=8,actual_initial_bench_rows=8,
        accounts=accounts,original_control_parity=parity,signal_and_input_parity=strategy_parity,split_journal_checks=split_checks,
        continuous_candidate_year_blocks=annual,user_target=p['user_target'],primary_25_25_achieved=target['meets_25_25'],
        predictive_gate_passed=False,predictive_rejection_retained=True,candidate_rejected=not target['meets_25_25'],
        prior_four_failed_accounts_preserved=True,no_failed_prefix_ROI_used=True,new_factor_analysis_calls=0,reused_factor_analysis_calls=36,
        original_source_capture=p['references'][0],one_material_event_completed=True,price_or_score_changes=0,
        new_market_requests=0,new_dividend_requests=0,event_sources_successfully_captured=1,event_source_capture_attempts=2,
        independent_oos=False,production_eligible=False,broader_goal_complete=False,orders_submitted=0,services_changed=0))
    print('VERIFIED8native benches;4exact controls;4identical signals/bridges;4SHW entitlement checks;primary target',target['meets_25_25'])
    for a in accounts:print(a['key'],f"CAGR{a['calendar_cagr']:.4%} DD{a['max_drawdown']:.4%}")


if __name__=='__main__':main()
