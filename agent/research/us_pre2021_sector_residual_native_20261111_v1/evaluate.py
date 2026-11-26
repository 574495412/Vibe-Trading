"""Verify native account evidence, IC and actual portfolio sector exposure."""
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,read,save,sha


def main():
    protocol=read(HERE/'protocol.json');screen=read(HERE/'screen_summary.json')
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    assert screen['factor_analysis_calls']==16
    predictive=[]
    for r in screen['results']:
        f=pd.read_csv(r['factor_csv'],index_col=0);v=pd.read_csv(r['return_csv'],index_col=0)
        assert f.index.equals(v.index) and list(f)==list(v) and len(f.columns)==505
        expected=[]
        for date in f.index:
            valid=f.loc[date].notna()&v.loc[date].notna();assert valid.sum()>=5
            expected.append(spearmanr(f.loc[date,valid],v.loc[date,valid]).statistic)
        actual=pd.read_csv(Path(r['result']['output_dir'])/'ic_series.csv',index_col=0).iloc[:,0]
        np.testing.assert_allclose(actual,expected,rtol=0,atol=1e-12)
        if r['split']=='all':
            s=r['result'];predictive.append(dict(cohort=r['cohort'],policy=r['factor'],ic=s['ic_mean'],ir=s['ir'],positive_ratio=s['ic_positive_ratio'],months=s['ic_count'],
                passed=s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55))
    members=read(protocol['inputs']['sectors']['path'])['rows'];sectors={r['symbol']+'.US':r['sector'] for r in members}
    accounts=[];parities=[];exposure=[];benchmarks={};comparisons=[]
    fig,axes=plt.subplots(2,2,figsize=(13,8),sharex='col',gridspec_kw={'height_ratios':[2,1]})
    colors={'full':'#176B87','residual':'#C46F34','benchmark':'#6B7280'}
    for col,cohort in enumerate(['early','later']):
        out=HERE/'runtime'/f'accounts_{cohort}_v1';audits=read(out/'per_account_audits.json')
        assert len(audits)==4 and all(a['complete'] and a['status']=='ok' for a in audits)
        with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==4
            assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        assert len(read(out/'research_artifacts_disabled.json'))==7
        baseline=read(HERE/'runtime'/f'inputs_{cohort}/prior_full_accounts.json')
        source=read(protocol['inputs'][cohort+'_accounts']['path'])
        spy=[a for a in source['completed_accounts' if cohort=='early' else 'final_accounts'] if a['policy']=='benchmark']
        assert len(spy)==2;benchmarks[cohort]=spy
        for a in audits:
            run=Path(a['run_dir']);art=run/'artifacts';e=pd.read_csv(art/'equity.csv')
            assert read(run/'state.json')['status']=='success'
            assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
            b=read(run/'bench_readback.json');assert len(b)==1 and b[0]['bench_type']=='initial'
            values=np.r_[10000.,e.equity.to_numpy()]
            np.testing.assert_allclose([values[-1]/10000-1,np.min(values/np.maximum.accumulate(values)-1)],[a['total_return'],a['max_drawdown']],rtol=0,atol=1e-12)
            assert not any(x['kind']=='dividend' for x in read(art/'corporate_action_journal.json'))
            if a['policy']=='full':
                prior=next(x for x in baseline if x['cost']==a['cost']);old=Path(prior['run_dir'])/'artifacts'
                left=e[['timestamp','ret','equity','drawdown']];right=pd.read_csv(old/'equity.csv')[left.columns]
                pd.testing.assert_frame_equal(left,right,check_exact=True)
                financial=['fills.jsonl','trades.csv','positions.csv','target_positions.csv','cash_account_journal.json','corporate_action_journal.json']
                for name in financial:assert sha(art/name)==sha(old/name),(a['key'],name)
                parities.append(dict(key=a['key'],prior=prior['run_dir'],nav_return_drawdown_exact=True,financial_files_exact=financial))
            # Native positions.csv contains actual marked position weights / NAV.
            weights=pd.read_csv(art/'positions.csv',index_col=0)
            assert (weights.to_numpy()>=-1e-10).all()
            groups=pd.Index([sectors.get(c,'UNCLASSIFIED_RECEIVED_SECURITY') for c in weights.columns])
            sector_weights=weights.T.groupby(groups).sum().T
            invested=weights.sum(axis=1);valid=invested.gt(1e-10)
            shares=sector_weights.loc[valid].div(invested.loc[valid],axis=0)
            sector_weights.to_csv(run/'actual_sector_nav_weights.csv')
            stat=dict(key=a['key'],source=str(art/'positions.csv'),source_sha256=sha(art/'positions.csv'),
                source_definition='Native post-fill marked unlevered positions / NAV; no reconstruction of trades',
                average_max_sector_share_of_NAV=float(sector_weights.max(axis=1).mean()),peak_sector_share_of_NAV=float(sector_weights.max(axis=1).max()),
                average_sector_HHI_of_stock_book=float(shares.pow(2).sum(axis=1).mean()),
                mean_sector_share_of_NAV={k:float(v) for k,v in sector_weights.mean().items()},
                maximum_single_name_NAV_weight=float(weights.max().max()))
            exposure.append(stat);accounts.append(a)
        for cost in protocol['costs']:
            full=next(a for a in audits if a['policy']=='full' and a['cost']==cost)
            new=next(a for a in audits if a['policy']=='residual' and a['cost']==cost)
            bm=next(a for a in spy if a['cost']==cost)
            comparisons.append(dict(cohort=cohort,cost=cost,cagr_delta=new['calendar_cagr']-full['calendar_cagr'],
                drawdown_delta=new['max_drawdown']-full['max_drawdown'],
                incremental_passed=new['calendar_cagr']>full['calendar_cagr'] and new['max_drawdown']>=full['max_drawdown'],
                absolute_reference_screen_passed=new['calendar_cagr']>=.15 and new['max_drawdown']>=-.20,
                cagr_above_SPY=new['calendar_cagr']>bm['calendar_cagr'],drawdown_no_worse_than_SPY=new['max_drawdown']>=bm['max_drawdown']))
        for a in audits+[next(a for a in spy if a['cost']=='standard')]:
            if a['cost']!='standard':continue
            e=pd.read_csv(Path(a['run_dir'])/'artifacts/equity.csv');d=pd.to_datetime(e.timestamp)
            axes[0,col].plot(d,e.equity/10000,label=a['policy'],color=colors[a['policy']],lw=1.6)
            axes[1,col].plot(d,100*e.drawdown,color=colors[a['policy']],lw=1.1)
        axes[0,col].set_title('2021 - 2022' if cohort=='early' else 'Jan 2023 - Sep 2026',loc='left');axes[0,col].legend(frameon=False)
    for ax in axes.ravel():ax.grid(alpha=.2);ax.spines[['top','right']].set_visible(False)
    axes[0,0].set_ylabel('Native NAV / initial USD 10,000');axes[1,0].set_ylabel('Drawdown (%)')
    fig.suptitle('Three-factor composite | fixed2020 sector score residualization',x=.07,ha='left')
    fig.text(.07,.015,'Separate USD 10,000 native accounts. Standard costs included; cash dividends excluded. Score neutrality is not portfolio neutrality.',fontsize=9)
    fig.tight_layout(rect=(0,.035,1,.96));fig.savefig(HERE/'native_results.png',dpi=150);plt.close(fig)
    result=dict(actual_native_accounts=8,actual_initial_bench_rows=8,native_factor_analysis_calls=16,independent_spearman_checks=16,
        original_members=505,accounts=accounts,benchmarks=benchmarks,predictive=predictive,exposure=exposure,baseline_parity=parities,
        comparisons=comparisons,frozen_joint_economic_gate_passed=all(x['incremental_passed'] for x in comparisons),
        predictive_gate_passed=all(x['passed'] for x in predictive if x['policy']=='residual'),
        disabled_local_clones=14,new_market_data_requests=0,source_HTTP_requests=3,
        independent_oos=False,production_eligible=False,broader_goal_complete=False)
    save(HERE/'results.json',result)
    print('VERIFIED8 native accounts/benches,16 factor diagnostics,4 exact baseline replicas;goal incomplete')
    for a in accounts:print(a['key'],f"CAGR {a['calendar_cagr']:.4%} DD {a['max_drawdown']:.4%}")


if __name__=='__main__':main()
