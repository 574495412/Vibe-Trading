"""Read actual native runs, verify diagnostics and keep incomplete returns UNKNOWN."""
from pathlib import Path
import importlib.util
import sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import HERE,read,save,sha

FINANCIAL=['equity.csv','fills.jsonl','trades.csv','positions.csv','target_positions.csv','cash_account_journal.json','corporate_action_journal.json','metrics.csv']


def main():
    p=read(HERE/'protocol.json');receipts=read(HERE/'screen_summary.json')['results']
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    assert len(receipts)==36
    predictive=[]
    for record in receipts:
        f=pd.read_csv(record['factor_csv'],index_col=0);y=pd.read_csv(record['return_csv'],index_col=0)
        assert f.index.equals(y.index) and f.columns.equals(y.columns)
        expected=[];dates=[];products=np.ones(5);group_rows=[];order={s:i for i,s in enumerate(f.columns)}
        for day in f.index:
            valid=f.loc[day].notna()&y.loc[day].notna()
            if valid.sum()<5:continue
            value=spearmanr(f.loc[day,valid],y.loc[day,valid]).statistic
            if np.isfinite(value):expected.append(value);dates.append(day)
            names=sorted(f.columns[valid],key=lambda s:(f.at[day,s],order[s]));n=len(names)
            for group in range(5):
                subset=[s for rank,s in enumerate(names) if group*(n-1)/5<rank<=(group+1)*(n-1)/5 or group==0 and rank==0]
                products[group]*=1+sum(y.at[day,s] for s in subset)/len(subset)
            group_rows.append(products.copy())
        folder=Path(record['result']['output_dir']);observed=pd.read_csv(folder/'ic_series.csv',index_col=0).iloc[:,0]
        assert list(observed.index)==dates
        np.testing.assert_allclose(observed,expected,atol=1e-12,rtol=0)
        np.testing.assert_allclose(pd.read_csv(folder/'group_equity.csv',index_col=0).to_numpy(),group_rows,atol=1e-11,rtol=0)
        if record['split']=='all':
            r=record['result'];predictive.append(dict(cohort=record['cohort'],score=record['score'],IC=r['ic_mean'],IR=r['ir'],positive_ratio=r['ic_positive_ratio'],
                observations=r['ic_count'],passed=r['ic_mean']>.03 and r['ir']>.5 and r['ic_positive_ratio']>.55))
    spec=importlib.util.spec_from_file_location('native_audit',HERE/'audit_cash.py');owner=importlib.util.module_from_spec(spec);spec.loader.exec_module(owner)
    accounts=[];failures=[];cached=[];parity=[];comparisons=[];targets=[];qa=[];bench_counts={}
    for cohort,rules in p['cohorts'].items():
        folder=HERE/f'runtime/accounts_{cohort}_v1';rows=read(folder/'accounts.json');audits=read(folder/'per_account_audits.json')
        assert len(rows)==4 and len({a['key'] for a in rows})==4
        source=read(HERE/f'runtime/inputs_{cohort}/prior_full_accounts.json');assert len(source)==2
        prepared=read(HERE/f'runtime/inputs_{cohort}/prepared.json')['markets']['US']
        qa.append(dict(cohort=cohort,**read(HERE/f'runtime/inputs_{cohort}/moment_verification.json')))
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            db.row_factory=sqlite3.Row
            bench_counts[cohort]=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
            assert bench_counts[cohort]==len(audits)
            for row in rows:
                run=Path(row['run_dir'])
                if row['status']!='ok':
                    a=owner.audit_account(row,prepared,dict(p,markets={'US':rules}),db)
                    assert not a['complete'] and a['return_evidence']=='UNKNOWN'
                    receipt=read(run/'backtest_tool_receipt.json');text=receipt.get('stderr','')+'\n'+receipt.get('stdout','')
                    assert 'UNRESOLVED_MATERIAL_ACTION' in text and 'SHW.US' in text and '2021-04-01' in text
                    a['failure_reason']='UNRESOLVED_MATERIAL_ACTION:SHW.US:2021-04-01:EARLY_VENDOR_PRICE_ADJUSTMENT_NOT_LEGAL_ENTITLEMENT'
                    a['failed_prefix_metrics_used']=False
                    failures.append(a);save(run/'failure_audit.json',a)
                else:
                    assert read(run/'state.json')['status']=='success'
                    a=next(a for a in audits if a['key']==row['key']);assert a['complete'] and a['bench_rows']==1
                    actual=db.execute('SELECT * FROM bench_history WHERE artifact_id=?',(row['artifact_id'],)).fetchall()
                    assert len(actual)==1 and actual[0]['run_dir']==str(run)
                    assert abs(actual[0]['max_drawdown']-a['max_drawdown'])<2e-6
                    provenance=read(run/'research_provenance.json')
                    for name,key in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]:assert sha(run/name)==provenance[key]
                    if a['policy']=='common':
                        original=Path(next(b for b in source if b['cost']==a['cost'])['run_dir'])/'artifacts'
                        for name in FINANCIAL:assert sha(run/'artifacts'/name)==sha(original/name),(row['key'],name)
                        parity.append(dict(key=row['key'],financial_files_exact=FINANCIAL))
                    accounts.append(a)
        for a in source:
            run=Path(a['run_dir']);assert read(run/'state.json')['status']=='success'
            with sqlite3.connect((run.parent.parent/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
                actual=db.execute('SELECT run_dir,max_drawdown FROM bench_history WHERE artifact_id=?',(a['artifact_id'],)).fetchall()
                assert len(actual)==1 and actual[0][0]==str(run) and abs(actual[0][1]-a['max_drawdown'])<2e-6
            cached.append(dict(**a,reused_cached_native_control=True))
        for cost in p['costs']:
            candidate=next((a for a in audits if a['policy']=='augmented' and a['cost']==cost),None)
            targets.append(dict(cohort=cohort,policy='augmented',cost=cost,complete=candidate is not None,
                return_evidence='COMPLETE' if candidate else 'UNKNOWN',
                meets_25_25=candidate['calendar_cagr']>=.25 and candidate['max_drawdown']>=-.25 if candidate else None,
                calendar_cagr=candidate['calendar_cagr'] if candidate else None,max_drawdown=candidate['max_drawdown'] if candidate else None,
                primary_user_target=cohort=='continuous' and cost=='standard'))
            for control in ('full','common'):
                baseline=next(a for a in (source if control=='full' else audits) if a['policy']==control and a['cost']==cost)
                comparisons.append(dict(cohort=cohort,cost=cost,control=control,complete=candidate is not None,
                    cagr_delta=candidate['calendar_cagr']-baseline['calendar_cagr'] if candidate else None,
                    drawdown_delta=candidate['max_drawdown']-baseline['max_drawdown'] if candidate else None))
    qualified=all(a['passed'] for a in predictive if a['cohort'] in ('early','later') and a['score'] in ('raw_coskew','augmented'))
    groups={}
    for a in accounts+cached:
        digest=tuple(sha(Path(a['run_dir'])/'artifacts'/name) for name in FINANCIAL)
        groups.setdefault(digest,[]).append(a['key'])
    save(HERE/'results.json',dict(native_attempts=12,actual_successful_native_accounts=len(accounts),actual_initial_bench_rows=sum(bench_counts.values()),bench_counts=bench_counts,
        unknown_return_accounts=failures,accounts=accounts,cached_full_controls=cached,cached_control_count=6,
        original_financial_parity=parity,predictive=predictive,predictive_gate=qualified,candidate_rejected=not qualified,
        target_status=targets,primary_25_25_status=next(a for a in targets if a['primary_user_target'])['meets_25_25'],
        comparisons=comparisons,moment_verification=qa,independent_scalar_stock_months=sum(x.get('independent_scalar_stock_months',0) for x in qa),
        native_factor_analysis_calls=36,independent_IC_checks=36,independent_group_curve_checks=36,
        distinct_complete_financial_paths=len(groups),identical_financial_groups=[v for v in groups.values() if len(v)>1],
        new_economic_factor=1,new_market_requests=0,new_dividend_requests=0,new_event_requests=0,new_source_requests=1,
        independent_oos=False,production_eligible=False,broader_goal_complete=False))
    print('EVALUATED',len(accounts),'complete native accounts;',len(failures),'UNKNOWN;36 diagnostic oracles;scalar stock-months',sum(x.get('independent_scalar_stock_months',0) for x in qa))
    for a in accounts:print(a['key'],f"CAGR{a['calendar_cagr']:.4%} DD{a['max_drawdown']:.4%}")


if __name__=='__main__':main()
