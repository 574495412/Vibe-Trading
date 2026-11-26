"""Verify actual native clocks and fixed-phase factor diagnostics."""
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import HERE,read,save,sha

FINANCIAL=['fills.jsonl','trades.csv','positions.csv','target_positions.csv','cash_account_journal.json','corporate_action_journal.json']


def spells(positions):
    output=[]
    for symbol in positions:
        present=positions[symbol].gt(1e-10)
        if not present.any():continue
        start=None
        for i,(date,held) in enumerate(present.items()):
            if held and start is None:start=(date,i)
            elif not held and start is not None:
                output.append(dict(symbol=symbol,first_positive_close=str(start[0].date()),first_zero_close=str(date.date()),calendar_days=(date-start[0]).days,sessions=i-start[1],censored=False));start=None
        if start is not None:output.append(dict(symbol=symbol,first_positive_close=str(start[0].date()),last_observed_close=str(positions.index[-1].date()),censored=True))
    return output


def main():
    p=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    screen=read(HERE/'screen_summary.json');assert len(screen['results'])==120
    phase_rows=[];groups=[];ICs={}
    for r in screen['results']:
        f=pd.read_csv(r['factor_csv'],index_col=0);y=pd.read_csv(r['return_csv'],index_col=0)
        assert f.index.equals(y.index) and f.columns.equals(y.columns) and len(f.columns)==505
        expected=[];dates=[]
        for day in f.index:
            valid=f.loc[day].notna()&y.loc[day].notna()
            if valid.sum()<5:continue
            value=spearmanr(f.loc[day,valid],y.loc[day,valid]).statistic
            if np.isfinite(value):expected.append(value);dates.append(day)
        folder=Path(r['result']['output_dir']);observed=pd.read_csv(folder/'ic_series.csv',index_col=0).iloc[:,0]
        assert list(observed.index)==dates;np.testing.assert_allclose(observed,expected,atol=1e-12,rtol=0)
        # Independently assign stable lexicographic ordinal groups. Prices and
        # labels stay in input preparation; these are gross prediction groups,
        # not an account or a new trade universe selected using future labels.
        product=np.ones(5);rows=[]
        for day in f.index:
            valid=[s for s in f.columns if pd.notna(f.at[day,s]) and pd.notna(y.at[day,s])]
            if len(valid)<5:continue
            ordinal=sorted(valid,key=lambda s:(f.at[day,s],list(f.columns).index(s)))
            for g in range(5):
                members=[s for rank,s in enumerate(ordinal) if (g*(len(ordinal)-1)/5)<rank<=((g+1)*(len(ordinal)-1)/5) or (g==0 and rank==0)]
                product[g]*=1+sum(y.at[day,s] for s in members)/len(members)
            rows.append(product.copy())
        actual=pd.read_csv(folder/'group_equity.csv',index_col=0)
        np.testing.assert_allclose(actual.to_numpy(),np.asarray(rows),atol=1e-11,rtol=0)
        clock=r['clock'];assert all(a['label_end']<=b['decision'] for a,b in zip(clock[:-1],clock[1:]))
        v=r['result'];passed=v['ic_mean']>.03 and v['ir']>.5 and v['ic_positive_ratio']>.55
        phase_rows.append(dict(cohort=r['cohort'],horizon=r['horizon'],phase=r['phase'],score=r['score'],IC=v['ic_mean'],IR=v['ir'],positive_ratio=v['ic_positive_ratio'],observations=v['ic_count'],raw_thresholds_passed=passed,sufficient_independent_blocks=v['ic_count']>=12,qualified=passed and v['ic_count']>=12))
        key=(r['cohort'],r['horizon'],r['score']);ICs.setdefault(key,[]).append(observed)
        groups.append(dict(cohort=r['cohort'],horizon=r['horizon'],phase=r['phase'],score=r['score'],terminal_group_diagnostic_NAV=actual.iloc[-1].to_dict(),nonoverlapping=True,funded_account=False))
    summaries=[]
    for (cohort,horizon,score),parts in ICs.items():
        values=pd.concat(parts).sort_index();assert not values.index.duplicated().any()
        ph=[a for a in phase_rows if (a['cohort'],a['horizon'],a['score'])==(cohort,horizon,score)]
        summaries.append(dict(cohort=cohort,horizon=horizon,score=score,pooled_descriptive_IC=float(values.mean()),pooled_descriptive_IR=float(values.mean()/values.std(ddof=1)),monthly_rows=len(values),phase_IC_min=min(a['IC'] for a in ph),phase_IC_max=max(a['IC'] for a in ph),phase_IR_min=min(a['IR'] for a in ph),phase_IR_max=max(a['IR'] for a in ph),minimum_nonoverlap_samples=min(a['observations'] for a in ph),all_phases_qualified=all(a['qualified'] for a in ph),pooled_rows_not_independent=horizon>1))
    accounts=[];parity=[];holding=[]
    for cohort in p['cohorts']:
        folder=HERE/'runtime'/f'accounts_{cohort}_v1';auds=read(folder/'per_account_audits.json');assert len(auds)==2 and all(a['complete'] for a in auds)
        old=read(p['inputs'][cohort+'_accounts']['path']);old=[a for a in old if a['policy']=='full'];assert len(old)==2
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==2
        for a in auds:
            run=Path(a['run_dir']);art=run/'artifacts';prior=next(x for x in old if x['cost']==a['cost']);before=Path(prior['run_dir'])/'artifacts'
            assert read(run/'state.json')['status']=='success' and a['bench']['status']=='recorded'
            for name in FINANCIAL:assert sha(art/name)==sha(before/name),(a['key'],name)
            columns=['timestamp','equity','ret','drawdown'];pd.testing.assert_frame_equal(pd.read_csv(art/'equity.csv')[columns],pd.read_csv(before/'equity.csv')[columns],check_exact=True)
            metric=pd.read_csv(art/'metrics.csv');old_metric=pd.read_csv(before/'metrics.csv')
            pd.testing.assert_frame_equal(metric.reindex(columns=old_metric.columns),old_metric,check_exact=True)
            trades=pd.read_csv(art/'trades.csv');exits=trades.loc[trades.event.eq('exit')]
            bars=round(float(exits.loc[exits.holding_bars.ge(0),'holding_bars'].mean()),1)
            days=round(float(exits.loc[exits.holding_days.ge(0),'holding_days'].mean()),4)
            assert metric.avg_holding_bars.iloc[0]==bars==metric.avg_holding_days.iloc[0]
            assert metric.avg_holding_calendar_days.iloc[0]==days and metric.holding_calendar_count.iloc[0]==len(exits)
            pos=pd.read_csv(art/'positions.csv',index_col=0,parse_dates=True);presence=spells(pos)
            assert presence and not any(s['censored'] for s in presence)
            save(run/'position_presence_spells.json',presence)
            holding.append(dict(key=a['key'],cohort=cohort,cost=a['cost'],native_weighted_holding_bars=bars,native_first_entry_calendar_days=days,completed_trade_records=len(exits),presence_spells=len(presence),mean_presence_calendar_days=float(np.mean([s['calendar_days'] for s in presence])),median_presence_calendar_days=float(np.median([s['calendar_days'] for s in presence])),median_presence_sessions=float(np.median([s['sessions'] for s in presence])),note='Daily positive-position spells; not lot age or an independent portfolio. Partial exits count separately in trade averages.'))
            parity.append(dict(key=a['key'],prior_run=prior['run_dir'],financial_files_exact=FINANCIAL,own_NAV_return_drawdown_exact=True,all_legacy_metric_columns_exact=True,new_metric_columns=['avg_holding_bars','avg_holding_calendar_days','holding_calendar_count']))
            accounts.append(a)
    qualification={str(h):all(s['all_phases_qualified'] for s in summaries if s['score']=='full' and s['horizon']==h) for h in [1,3,6]}
    save(HERE/'results.json',dict(native_factor_analysis_calls=120,independent_spearman_checks=120,independent_group_curve_checks=120,phases=phase_rows,horizon_summary=summaries,group_diagnostics=groups,full_blend_horizon_qualified=qualification,accounts=accounts,actual_native_account_replays=4,actual_initial_bench_rows=4,financial_parity=parity,holding=holding,one_month_diagnostic_replicas=10,new_strategy_candidates=0,new_market_requests=0,new_dividend_requests=0,new_event_requests=0,independent_oos=False,production_eligible=False,goal_complete=False))
    print('VERIFIED120 IC and120 group-curve oracles;4 native benches/unchanged financial paths;holding units corrected',qualification)

if __name__=='__main__':main()
