"""Audit actual successful and failed native runs, never failed-prefix returns."""
from pathlib import Path
import sqlite3
import importlib.util
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,read,save,sha


def main():
    p=read(HERE/'protocol.json');screen=read(HERE/'screen_summary.json')
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    receipts=screen['results']+read(HERE/'supporting_model_factor_receipts.json')
    assert len(receipts)==90
    predictive=[];skipped_ic=[]
    for r in receipts:
        f=pd.read_csv(r['factor_csv'],index_col=0);y=pd.read_csv(r['return_csv'],index_col=0)
        assert f.index.equals(y.index) and list(f)==list(y) and len(f.columns)==505
        expected=[];ic_dates=[]
        for day in f.index:
            valid=f.loc[day].notna()&y.loc[day].notna()
            if valid.sum()<5:
                skipped_ic.append(dict(cohort=r['cohort'],split=r['split'],factor=r['factor'],date=str(day),valid_pairs=int(valid.sum())))
                continue
            value=spearmanr(f.loc[day,valid],y.loc[day,valid]).statistic
            if np.isfinite(value):expected.append(value);ic_dates.append(day)
        observed=pd.read_csv(Path(r['result']['output_dir'])/'ic_series.csv',index_col=0).iloc[:,0]
        assert observed.index.tolist()==ic_dates
        np.testing.assert_allclose(observed,expected,rtol=0,atol=1e-12)
        if r['split'] in ['all','supporting_fitted_months'] and r['factor'] in ['full','learned']:
            v=r['result'];predictive.append(dict(cohort=r['cohort'],policy=r['factor'],split=r['split'],ic=v['ic_mean'],ir=v['ir'],positive_ratio=v['ic_positive_ratio'],months=v['ic_count'],
                passed=v['ic_mean']>.03 and v['ir']>.5 and v['ic_positive_ratio']>.55))
    spec=importlib.util.spec_from_file_location('native_account_audit',HERE/'audit_cash.py');owner=importlib.util.module_from_spec(spec);spec.loader.exec_module(owner)
    accounts=[];failures=[];parity=[];benchmarks={};comparisons=[];funded=[]
    fig,axes=plt.subplots(2,2,figsize=(13,8),sharex='col',gridspec_kw={'height_ratios':[2,1]})
    colors={'full':'#176B87','learned':'#C46F34','benchmark':'#6B7280'}
    missing=pd.read_csv(HERE/'runtime/model/filing_missing.csv',index_col=0,parse_dates=True)
    for col,cohort in enumerate(['early','later']):
        folder=HERE/'runtime'/f'accounts_{cohort}_v1';rows=read(folder/'accounts.json');audits=read(folder/'per_account_audits.json')
        prep=read(HERE/'runtime'/f'inputs_{cohort}/prepared.json')['markets']['US']
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            db.row_factory=sqlite3.Row
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==len(audits)
            for row in rows:
                if row['status']!='ok':
                    audited=owner.audit_account(row,prep,dict(p,markets={'US':p['cohorts'][cohort]}),db)
                    assert not audited['complete'] and audited['return_evidence']=='UNKNOWN' and row['bench_rows']==0
                    failures.append(audited)
        original=read(p['inputs'][cohort+'_accounts']['path']);prior_rows=original['completed_accounts' if cohort=='early' else 'final_accounts']
        prior=[a for a in prior_rows if a['policy']=='combined'];spy=[a for a in prior_rows if a['policy']=='benchmark'];benchmarks[cohort]=spy
        for a in audits:
            assert a['complete'] and a['status']=='ok'
            run=Path(a['run_dir']);art=run/'artifacts';e=pd.read_csv(art/'equity.csv')
            assert read(run/'state.json')['status']=='success' and read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
            b=read(run/'bench_readback.json');assert len(b)==1 and b[0]['bench_type']=='initial'
            values=np.r_[10000.,e.equity.to_numpy()]
            np.testing.assert_allclose([values[-1]/10000-1,np.min(values/np.maximum.accumulate(values)-1)],[a['total_return'],a['max_drawdown']],rtol=0,atol=1e-12)
            assert not any(x['kind']=='dividend' for x in read(art/'corporate_action_journal.json'))
            if a['policy']=='full':
                base=next(x for x in prior if x['cost']==a['cost']);old=Path(base['run_dir'])/'artifacts'
                left=e[['timestamp','ret','equity','drawdown']];right=pd.read_csv(old/'equity.csv')[left.columns]
                pd.testing.assert_frame_equal(left,right,check_exact=True)
                financial=['fills.jsonl','trades.csv','positions.csv','target_positions.csv','cash_account_journal.json','corporate_action_journal.json']
                for name in financial:assert sha(art/name)==sha(old/name),(a['key'],name)
                parity.append(dict(key=a['key'],prior=base['run_dir'],own_NAV_return_drawdown_exact=True,financial_files_exact=financial))
            if a['policy']=='learned':
                weights=pd.read_csv(art/'positions.csv',index_col=0,parse_dates=True);observations=[]
                cal=prep['calendars']['monthly']
                for decision,execution in zip(cal['decisions'],cal['executions']):
                    w=weights.loc[execution];flags=missing.loc[decision].reindex(w.index)
                    observations.append(dict(decision=decision,execution=execution,
                        funded_missing_F_NAV_weight=float(w.where(flags.eq(1),0).sum()),funded_known_F_NAV_weight=float(w.where(flags.eq(0),0).sum()),
                        funded_unclassified_feature_NAV_weight=float(w.where(flags.isna(),0).sum())))
                save(run/'funded_filing_coverage.json',observations)
                funded.append(dict(key=a['key'],average_funded_missing_F_NAV_weight=float(np.mean([x['funded_missing_F_NAV_weight'] for x in observations])),
                    average_funded_known_F_NAV_weight=float(np.mean([x['funded_known_F_NAV_weight'] for x in observations]))))
            accounts.append(a)
        for cost in p['costs']:
            baseline=next(a for a in audits if a['policy']=='full' and a['cost']==cost)
            model=[a for a in audits if a['policy']=='learned' and a['cost']==cost]
            if not model:
                comparisons.append(dict(cohort=cohort,cost=cost,complete=False,incremental_passed=None,return_evidence='UNKNOWN',reason='Incomplete native candidate account; no failed-prefix metrics'))
                continue
            a=model[0];bm=next(x for x in spy if x['cost']==cost)
            comparisons.append(dict(cohort=cohort,cost=cost,complete=True,cagr_delta=a['calendar_cagr']-baseline['calendar_cagr'],
                drawdown_delta=a['max_drawdown']-baseline['max_drawdown'],
                incremental_passed=a['calendar_cagr']>baseline['calendar_cagr'] and a['max_drawdown']>=baseline['max_drawdown'],
                secondary_research_reference_passed=a['calendar_cagr']>=.15 and a['max_drawdown']>=-.25 and a['calendar_cagr']>bm['calendar_cagr'],
                cagr_above_SPY=a['calendar_cagr']>bm['calendar_cagr'],drawdown_no_worse_than_SPY=a['max_drawdown']>=bm['max_drawdown']))
        for a in audits+[next(x for x in spy if x['cost']=='standard')]:
            if a['cost']!='standard':continue
            e=pd.read_csv(Path(a['run_dir'])/'artifacts/equity.csv');d=pd.to_datetime(e.timestamp)
            axes[0,col].plot(d,e.equity/10000,label=a['policy'],color=colors[a['policy']],lw=1.6)
            axes[1,col].plot(d,100*e.drawdown,color=colors[a['policy']],lw=1.1)
        axes[0,col].set_title(('2021 - 2022' if cohort=='early' else 'Jan 2023 - Sep 2026'),loc='left',fontsize=11)
        axes[0,col].legend(frameon=False)
    for ax in axes.ravel():ax.grid(alpha=.2);ax.spines[['top','right']].set_visible(False)
    axes[0,0].set_ylabel('Native NAV / initial USD 10,000');axes[1,0].set_ylabel('Drawdown (%)')
    fig.suptitle('Completed controls | Alpha158 candidate accounts incomplete',x=.07,ha='left')
    fig.text(.07,.015,'Candidate returns UNKNOWN; only completed full and benchmark controls shown. Standard costs; cash dividends excluded.',fontsize=9)
    fig.tight_layout(rect=(0,.035,1,.96));fig.savefig(HERE/'native_results.png',dpi=150);plt.close(fig)
    assert len(accounts)+len(failures)==8 and len(parity)==4
    joint=all(c.get('complete') and c.get('incremental_passed') for c in comparisons)
    model_diagnostics=[x for x in predictive if x['policy']=='learned' and x['split']=='all']
    predictive_pass=len(model_diagnostics)==2 and all(x['passed'] for x in model_diagnostics)
    save(HERE/'results.json',dict(native_attempts=8,actual_successful_native_accounts=len(accounts),actual_initial_bench_rows=len(accounts),failed_native_accounts=failures,
        accounts=accounts,benchmarks=benchmarks,baseline_parity=parity,comparisons=comparisons,predictive=predictive,funded_filing_coverage=funded,
        main_factor_analysis_calls=88,supporting_fitted_month_factor_analysis_calls=2,total_native_factor_analysis_calls=90,
        independent_spearman_checks=90,skipped_ic_observations=skipped_ic,frozen_joint_economic_gate_passed=joint,predictive_gate_passed=predictive_pass,
        secondary_reference_passed=all(c.get('secondary_research_reference_passed',False) for c in comparisons),
        unknown_failed_return_evidence_retained=bool(failures),new_market_data_requests=0,new_dividend_requests=0,source_HTTP_requests=1,
        independent_oos=False,production_eligible=False,broader_goal_complete=False))
    print('VERIFIED',len(accounts),'successful native accounts/benches;',len(failures),'UNKNOWN failures;90 factor diagnostics;4 exact baseline replicas;goal incomplete')
    for a in accounts:print(a['key'],f"CAGR {a['calendar_cagr']:.4%} DD {a['max_drawdown']:.4%}")


if __name__=='__main__':main()
