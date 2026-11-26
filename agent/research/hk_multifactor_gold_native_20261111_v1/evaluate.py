"""Inspect actual native books, source lot dates, capacity and sleeve exposures."""
from pathlib import Path
import sqlite3,json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from backtest.validation import paired_block_bootstrap
from common import HERE,read,save,sha


def main():
    p=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    prep=read(HERE/'runtime/inputs_v1/prepared.json')['markets']['HK'];plan=read(prep['portfolio_plan'])
    rows=[];exposures=[];lot_checks=0;post_single_lot_fills=0;capacity_checks=0;prefix=[]
    fig,axes=plt.subplots(2,1,figsize=(12,8),sharex=True,gridspec_kw={'height_ratios':[2,1]})
    colors={'stock':'#176B87','gold':'#A07A25','gold_trend':'#CAA858','mix':'#367E55','mix_trend':'#B05E45','benchmark':'#707781'}
    for cost in ['standard','stress']:
        folder=HERE/'runtime'/f'accounts_{cost}_v1';actual=read(folder/'accounts.json');audits=read(folder/'per_account_audits.json')
        assert len(actual)==len(audits)==12 and all(a['status']=='ok' and a['complete'] for a in audits)
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==12
        for a in audits:
            run=Path(a['run_dir']);art=run/'artifacts';cfg=read(run/'config.json')
            assert read(run/'state.json')['status']=='success' and read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
            benches=read(run/'bench_readback.json');assert len(benches)==1 and benches[0]['bench_type']=='initial'
            e=pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True);v=np.r_[100000,e.equity.to_numpy()]
            np.testing.assert_allclose([v[-1]/100000-1,np.min(v/np.maximum.accumulate(v)-1)],[a['total_return'],a['max_drawdown']],rtol=0,atol=1e-12)
            positions=pd.read_csv(art/'positions.csv',index_col=0,parse_dates=True);assert np.max(np.abs(positions.iloc[-1]))<1e-10
            stock=positions.reindex(columns=plan['stock_members']).sum(axis=1);gold=positions['2840.HK']
            exposures.append(dict(key=a['key'],stock_mean_NAV_weight=float(stock.mean()),gold_mean_NAV_weight=float(gold.mean()),
                total_mean_NAV_weight=float(positions.sum(axis=1).mean()),peak_single_asset_NAV_weight=float(positions.max().max()),
                remaining_is_cash_and_receivables_not_certified_spendable=True))
            fills=[json.loads(line) for line in (art/'fills.jsonl').read_text().splitlines()]
            for fill in fills:
                day=fill['timestamp'][:10]
                assert not(day in plan['exit_executions'] and fill['signed_quantity']>0),a['key']
                if fill['symbol']=='2840.HK':
                    lot=5 if day<'2025-06-30' else 1
                    assert abs(fill['signed_quantity']/lot-round(fill['signed_quantity']/lot))<1e-8
                    lot_checks+=1
                    if day>='2025-06-30' and abs(fill['signed_quantity'])%5:post_single_lot_fills+=1
            assert not any(x['symbol']=='2840.HK' for x in read(art/'corporate_action_journal.json'))
            decisions=read(art/'capacity_decisions.json');capacity_checks+=len(decisions)
            for d in decisions:assert d['admitted_quantity']<=d['prior_session_limit']+1e-8
            if a['policy']=='stock':
                previous=next(x for x in read(HERE/'runtime/inputs_v1/prior_stock_accounts.json') if x['cost']==cost and x['claim']==a['claim'])
                old=pd.read_csv(Path(previous['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True)
                pd.testing.assert_frame_equal(e.loc[:'2026-08-31',['ret','equity','drawdown']],old.loc[:'2026-08-31',['ret','equity','drawdown']],check_exact=True)
                prefix.append(dict(key=a['key'],until='2026-08-31',original_stock_path_exact=True,old_run=previous['run_dir']))
            if cost=='standard' and a['claim']=='zero':
                axes[0].plot(e.index,e.equity/100000,label=a['policy'],color=colors[a['policy']],lw=1.5)
                axes[1].plot(e.index,100*e.drawdown,color=colors[a['policy']],lw=1.)
            rows.append(a)
    cases={(a['policy'],a['cost'],a['claim']):a for a in rows};parity=[];checks=[];uncertainty=[]
    for policy in p['policies']:
        for cost in p['costs']:
            gross,zero=[Path(cases[(policy,cost,claim)]['run_dir'])/'artifacts' for claim in ['gross','zero']]
            names=['equity.csv','fills.jsonl','trades.csv','positions.csv','target_positions.csv','cash_account_journal.json','corporate_action_journal.json','timed_dividend_journal.json']
            identical=all(sha(gross/name)==sha(zero/name) for name in names)
            parity.append(dict(policy=policy,cost=cost,financial_files_identical=identical,files=names))
    def monthly(a):
        e=pd.read_csv(Path(a['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True).equity
        points=e.groupby(e.index.to_period('M')).last();values=points.to_numpy();ret=pd.Series(values/np.r_[100000,values[:-1]]-1,index=points.index.astype(str))
        years=(e.index[-1]-e.index[0]).days/365.25
        assert len(ret)==69
        return ret,69/years
    for candidate in ['mix','mix_trend']:
        for cost in p['costs']:
            for claim in p['claim_scenarios']:
                a=cases[(candidate,cost,claim)];b=cases[('stock',cost,claim)]
                checks.append(dict(candidate=candidate,cost=cost,claim=claim,cagr_delta=a['calendar_cagr']-b['calendar_cagr'],
                    drawdown_delta=a['max_drawdown']-b['max_drawdown'],passed=a['calendar_cagr']>b['calendar_cagr'] and a['max_drawdown']>=b['max_drawdown']))
            # Supporting descriptive inference, not a post-result promotion gate.
            a,b=cases[(candidate,cost,'zero')],cases[('stock',cost,'zero')]
            ra,annualization=monthly(a);rb,other=monthly(b);assert annualization==other
            stats=paired_block_bootstrap(ra,rb,block_length=6,n_bootstrap=100000,annualization=annualization,
                confidence=.95,seed=20261111,family_sizes=(1,4))
            assert abs(stats['cagr_spread']-(a['calendar_cagr']-b['calendar_cagr']))<1e-10
            uncertainty.append(dict(candidate=candidate,cost=cost,claim='zero',exploratory_supporting=True,result=stats))
    source_a=cases[('stock','standard','zero')];source_b=cases[('gold','standard','zero')]
    ea=pd.read_csv(Path(source_a['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True).ret.loc[:'2026-08-31']
    eb=pd.read_csv(Path(source_b['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True).ret.loc[:'2026-08-31']
    correlation=float(ea.corr(eb))
    axes[0].set_title('HK stock multifactor and gold | Jan 2021 - Sep 2026',loc='left');axes[0].set_ylabel('Native NAV / initial HKD 100,000')
    axes[1].set_ylabel('Drawdown (%)');axes[0].legend(ncol=3,frameon=False)
    for ax in axes:ax.grid(alpha=.2);ax.spines[['top','right']].set_visible(False)
    fig.text(.08,.015,'Standard costs / zero claim scenario. All policies share a native final-month exit campaign; actual capacity, lots and settlement apply.',fontsize=9)
    fig.tight_layout(rect=(0,.035,1,1));fig.savefig(HERE/'native_results.png',dpi=150);plt.close(fig)
    smoke=read(HERE/'runtime/smoke_v1/per_account_audits.json')[0];main=cases[('stock','standard','zero')]
    for name in ['equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json','corporate_action_journal.json']:
        assert sha(Path(smoke['run_dir'])/'artifacts'/name)==sha(Path(main['run_dir'])/'artifacts'/name)
    assert len(rows)==24 and len(prefix)==4 and lot_checks>0 and post_single_lot_fills>0
    save(HERE/'results.json',dict(primary_native_attempts=24,primary_complete_native_accounts=24,primary_actual_initial_benches=24,smoke_native_benches=1,
        accounts=rows,economic_checks=checks,candidate_gate={n:all(c['passed'] for c in checks if c['candidate']==n) for n in ['mix','mix_trend']},
        exposure=exposures,gross_zero_parity=parity,original_stock_prefix_parity=prefix,smoke_main_financial_parity=True,
        actual_gold_fill_lot_checks=lot_checks,actual_post_reduction_non5_multiple_fills=post_single_lot_fills,
        capacity_decisions_checked=capacity_checks,all_accounts_fully_liquidated=True,no_entries_during_planned_exit=True,
        stock_gold_native_daily_return_correlation_before_exit_campaign=correlation,uncertainty=uncertainty,
        new_factor_diagnostics=0,reused_unchanged_underlying_factor_diagnostics=45,independent_oos=False,production_eligible=False,broader_goal_complete=False))
    print('VERIFIED24 primary native accounts/benches +1 smoke;4 exact historical stock prefixes;gold lots,capacity,exit campaign audited;goal incomplete')
    for a in rows:
        if a['claim']=='zero':print(a['policy'],a['cost'],f"CAGR {a['calendar_cagr']:.4%} DD {a['max_drawdown']:.4%}")


if __name__=='__main__':main()
