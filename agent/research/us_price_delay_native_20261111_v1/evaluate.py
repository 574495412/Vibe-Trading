"""Audit native source formula evidence, actual benches and matched controls."""
from pathlib import Path
import sqlite3,importlib.util
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import HERE,read,save,sha

FINANCIAL=['equity.csv','fills.jsonl','trades.csv','positions.csv','target_positions.csv','cash_account_journal.json','corporate_action_journal.json','metrics.csv']


def main():
    p=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    receipts=read(HERE/'screen_summary.json')['results'];assert len(receipts)==32
    predictive=[]
    for r in receipts:
        f=pd.read_csv(r['factor_csv'],index_col=0);y=pd.read_csv(r['return_csv'],index_col=0);assert f.index.equals(y.index) and f.columns.equals(y.columns)
        expected=[];dates=[];products=np.ones(5);group_rows=[];order={s:i for i,s in enumerate(f.columns)}
        for day in f.index:
            valid=f.loc[day].notna()&y.loc[day].notna()
            if valid.sum()<5:continue
            ic=spearmanr(f.loc[day,valid],y.loc[day,valid]).statistic
            if np.isfinite(ic):expected.append(ic);dates.append(day)
            names=sorted(f.columns[valid],key=lambda s:(f.at[day,s],order[s]));n=len(names)
            for g in range(5):
                subset=[s for rank,s in enumerate(names) if g*(n-1)/5<rank<=(g+1)*(n-1)/5 or g==0 and rank==0]
                products[g]*=1+sum(y.at[day,s] for s in subset)/len(subset)
            group_rows.append(products.copy())
        folder=Path(r['result']['output_dir']);observed=pd.read_csv(folder/'ic_series.csv',index_col=0).iloc[:,0]
        assert list(observed.index)==dates;np.testing.assert_allclose(observed,expected,atol=1e-12,rtol=0)
        grouped=pd.read_csv(folder/'group_equity.csv',index_col=0);np.testing.assert_allclose(grouped.to_numpy(),np.asarray(group_rows),atol=1e-11,rtol=0)
        if r['split']=='all':
            v=r['result'];predictive.append(dict(cohort=r['cohort'],score=r['score'],IC=v['ic_mean'],IR=v['ir'],positive_ratio=v['ic_positive_ratio'],monthly_observations=v['ic_count'],passed=v['ic_mean']>.03 and v['ir']>.5 and v['ic_positive_ratio']>.55,annual_scores_repeat_monthly=True))
    spec=importlib.util.spec_from_file_location('native_audit',HERE/'audit_cash.py');owner=importlib.util.module_from_spec(spec);spec.loader.exec_module(owner)
    accounts=[];failures=[];parity=[];checks=[];exposure=[];groups={}
    fits=[]
    for cohort,rules in p['cohorts'].items():
        folder=HERE/'runtime'/f'accounts_{cohort}_v1';rows=read(folder/'accounts.json');audits=read(folder/'per_account_audits.json');assert len(rows)==6
        prepared=read(HERE/'runtime'/f'inputs_{cohort}/prepared.json')['markets']['US']
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            db.row_factory=sqlite3.Row;assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==len(audits)
            for row in rows:
                if row['status']!='ok':
                    a=owner.audit_account(row,prepared,dict(p,markets={'US':rules}),db);assert not a['complete'] and a['return_evidence']=='UNKNOWN';failures.append(a)
        source=read(p['inputs'][cohort+'_accounts']['path']);raw=pd.read_csv(HERE/'runtime'/f'inputs_{cohort}/raw_delay.csv',index_col=0,parse_dates=True)
        v=read(HERE/'runtime'/f'inputs_{cohort}/annual_fit_verification.json');fits.append(dict(cohort=cohort,**v))
        for a in audits:
            run=Path(a['run_dir']);art=run/'artifacts';assert read(run/'state.json')['status']=='success' and len(read(run/'bench_readback.json'))==1
            if a['policy']=='full':
                before=Path(next(b for b in source if b['cost']==a['cost'])['run_dir'])/'artifacts'
                for name in FINANCIAL:assert sha(art/name)==sha(before/name),(a['key'],name)
                parity.append(dict(key=a['key'],financial_files_exact=FINANCIAL))
            pos=pd.read_csv(art/'positions.csv',index_col=0,parse_dates=True);assert float(pos.iloc[-1].abs().max())<1e-10
            obs=[]
            for decision,execution in zip(prepared['calendars']['monthly']['decisions'],prepared['calendars']['monthly']['executions']):
                weights=pos.loc[execution];d=raw.loc[decision].reindex(weights.index);known=d.notna()
                obs.append(dict(decision=decision,execution=execution,known_delay_NAV_weight=float(weights.where(known,0).sum()),unknown_delay_NAV_weight=float(weights.where(~known,0).sum()),funded_weighted_delay=float((weights[known]*d[known]).sum()/weights[known].sum()) if weights[known].sum()>0 else None))
            save(run/'funded_delay_exposure.json',obs)
            exposure.append(dict(key=a['key'],known_delay_NAV_weight_mean=float(np.mean([x['known_delay_NAV_weight'] for x in obs])),unknown_delay_NAV_weight_mean=float(np.mean([x['unknown_delay_NAV_weight'] for x in obs])),funded_weighted_delay_mean=float(np.mean([x['funded_weighted_delay'] for x in obs if x['funded_weighted_delay'] is not None]))))
            digest=tuple(sha(art/name) for name in FINANCIAL);groups.setdefault(digest,[]).append(a['key']);accounts.append(a)
        cases={(a['policy'],a['cost']):a for a in audits}
        for control in ['full','common']:
            for cost in p['costs']:
                a=cases.get(('augmented',cost));b=cases.get((control,cost))
                if a is None or b is None:checks.append(dict(cohort=cohort,cost=cost,control=control,complete=False,passed=None,return_evidence='UNKNOWN'));continue
                checks.append(dict(cohort=cohort,cost=cost,control=control,complete=True,cagr_delta=a['calendar_cagr']-b['calendar_cagr'],drawdown_delta=a['max_drawdown']-b['max_drawdown'],passed=a['calendar_cagr']>b['calendar_cagr'] and a['max_drawdown']>=b['max_drawdown']))
    left=pd.read_csv(HERE/'runtime/inputs_early/r2_full.csv',index_col=0).loc['2022-07-29'];right=pd.read_csv(HERE/'runtime/inputs_later/r2_full.csv',index_col=0).loc['2022-12-30'];both=left.notna()&right.notna()
    overlap=dict(fit_year=2022,common_symbols=int(both.sum()),max_r2_difference=float((left[both]-right[both]).abs().max()),same_historical_overlap_not_independent=True)
    prediction=all(x['passed'] for x in predictive if x['score'] in ['raw_delay','augmented'])
    economic=all(x['complete'] and x['passed'] for x in checks)
    save(HERE/'results.json',dict(native_attempts=12,actual_successful_native_accounts=len(accounts),actual_initial_bench_rows=len(accounts),failed_unknown_accounts=failures,accounts=accounts,predictive=predictive,baseline_parity=parity,
        comparisons=checks,economic_gate=economic,predictive_gate=prediction,candidate_rejected=not(economic and prediction),exposure=exposure,annual_fit_verification=fits,overlap_2022_consistency=overlap,
        distinct_complete_financial_paths=len(groups),identical_financial_path_groups=[x for x in groups.values() if len(x)>1],native_factor_analysis_calls=32,independent_IC_checks=32,independent_group_curve_checks=32,
        new_economic_factor=1,new_market_requests=0,new_dividend_requests=0,new_event_requests=0,independent_oos=False,production_eligible=False,broader_goal_complete=False))
    print('EVALUATED',len(accounts),'native benches,',len(failures),'UNKNOWN failures;32 native diagnostics;economic',economic,'predictive',prediction,'distinct complete paths',len(groups))
    for a in accounts:print(a['key'],f"CAGR{a['calendar_cagr']:.4%} DD{a['max_drawdown']:.4%}")

if __name__=='__main__':main()
