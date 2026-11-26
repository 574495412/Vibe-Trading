"""Independent calendar/lag/IC/group-curve audit; no funded account simulation."""
from collections import Counter
from math import fsum
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from scipy.stats import spearmanr
from common import HERE,ROOT,read,sha,save


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')
def monthly(path):
    f=pd.read_csv(path,index_col=0,float_precision='round_trip');f.index=pd.PeriodIndex(f.index,freq='M');return f


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    frozen=read(HERE/'implementation_freeze.json')
    for p,h in {**frozen['owner_hashes'],**frozen['input_hashes']}.items():assert sha(p)==h,p
    protocol=read(HERE/'protocol.json');out=HERE/'runtime';assert read(out/'completion.json')['status']=='complete'
    price=panel(ROOT/protocol['inputs']['price']);blocked=panel(ROOT/protocol['inputs']['nonordinary'])
    baseline=panel(ROOT/protocol['inputs']['baseline']);raw=panel(out/'raw_offseason_reversal.csv')
    labels=panel(ROOT/protocol['inputs']['labels']);counts=panel(out/'available_lag_count.csv')
    assert baseline.index.equals(raw.index)and baseline.columns.equals(raw.columns)
    assert labels.index.equals(raw.index)and labels.columns.equals(raw.columns)
    saved_prices=monthly(out/'monthly_close.csv');saved_returns=monthly(out/'monthly_return.csv')
    saved_events=monthly(out/'monthly_events.csv');saved_clear=monthly(out/'identity_clear.csv')
    months=saved_prices.index;codes=price.columns
    cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2026-11-01')
    assert price.index.equals(cal.sessions_in_range(price.index[0],price.index[-1]))
    observed=np.full(saved_prices.shape,np.nan);events=np.zeros(saved_prices.shape,dtype=bool);ends=[]
    daily_cells=0
    for i,m in enumerate(months):
        sessions=cal.sessions_in_range(m.start_time,m.end_time.normalize());ends.append(sessions[-1])
        values=price.reindex(sessions).to_numpy();flags=blocked.reindex(sessions).to_numpy()
        valid=np.isfinite(values).all(axis=0)&(values>0).all(axis=0)
        observed[i,valid]=values[-1,valid];events[i]=np.any(flags,axis=0);daily_cells+=values.size
    assert np.array_equal(observed,saved_prices.to_numpy(),equal_nan=True)
    assert np.array_equal(events,saved_events.to_numpy())
    returns=np.full(observed.shape,np.nan)
    for i in range(1,len(months)):
        valid=np.isfinite(observed[i])&np.isfinite(observed[i-1])&~events[i]
        returns[i,valid]=observed[i,valid]/observed[i-1,valid]-1.
    assert np.array_equal(returns,saved_returns.to_numpy(),equal_nan=True)
    clear=np.array([~np.any(events[max(0,i-58):i+1],axis=0)for i in range(len(months))])
    assert np.array_equal(clear,saved_clear.to_numpy())
    positions={day:i for i,day in enumerate(ends)}
    states=finite_scores=lag_terms=0;max_score_error=0.;support=[];unknowns=Counter()
    for day in baseline.index:
        i=positions[day]
        for j,symbol in enumerate(codes):
            past=[]
            # Independently enumerate calendar-year/month positions rather than
            # importing the native lag constant or helper.
            for year in range(2,6):
                for offset in range(12):
                    lag=(year-1)*12+offset
                    if (lag+1)%12==0 or i-lag<0:continue
                    value=returns[i-lag,j]
                    if np.isfinite(value):past.append(float(value))
            assert int(counts.at[day,symbol])==len(past)
            expected=None
            if pd.isna(baseline.at[day,symbol]):unknowns['baseline_ineligible']+=1
            elif not clear[i,j]:unknowns['historical_identity_boundary']+=1
            elif not np.isfinite(observed[i,j]):unknowns['current_month_price_unknown']+=1
            elif not np.isfinite(returns[i,j]):unknowns['native_current_return_input_unknown']+=1
            elif not past:unknowns['no_available_source_lags']+=1
            else:expected=-fsum(past)/len(past)
            actual=raw.at[day,symbol]
            if expected is None:assert pd.isna(actual),(day,symbol)
            else:
                error=abs(actual-expected);assert error<1e-14,(day,symbol,error)
                max_score_error=max(max_score_error,error);finite_scores+=1;lag_terms+=len(past);support.append(len(past))
            states+=1
    assert states==20790 and finite_scores==read(HERE/'screen_results.json')['raw_finite_cells']
    ic_rows=nav_points=0;max_ic=max_nav=0.
    for split in ['all','first_half','second_half']:
        folder=out/'diagnostics'/split;f=panel(folder/'factor.csv');r=panel(folder/'returns.csv')
        actual_ic=panel(folder/'analysis/ic_series.csv');actual_nav=panel(folder/'analysis/group_equity.csv');levels=np.ones(5)
        for day in f.index:
            valid=[s for s in f if np.isfinite(f.at[day,s])and np.isfinite(r.at[day,s])]
            expected=spearmanr([f.at[day,s]for s in valid],[r.at[day,s]for s in valid]).statistic
            error=abs(float(actual_ic.loc[day].iloc[0])-expected);assert error<1e-12
            max_ic=max(max_ic,error);ic_rows+=1
            ordered=sorted(valid,key=lambda s:f.at[day,s]);groups=[[]for _ in range(5)]
            for rank,symbol in enumerate(ordered,1):groups[min(4,max(0,(5*(rank-1)-1)//(len(ordered)-1)))].append(symbol)
            levels*=1+np.array([fsum(float(r.at[day,s])for s in group)/len(group)for group in groups])
            error=float(np.max(np.abs(levels-actual_nav.loc[day].to_numpy())));assert error<1e-12
            max_nav=max(max_nav,error);nav_points+=5
    assert sha(out/'raw_offseason_reversal.csv')==read(HERE/'preflight_causality_failure.json')['old_raw_score_sha256']
    artifact=read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').as_uri()+'?mode=ro',uri=True)as db:
        assert db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]=='disabled'
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
    for p,h in {**frozen['owner_hashes'],**frozen['input_hashes']}.items():assert sha(p)==h,p
    result=dict(daily_price_cells_checked=daily_cells,calendar_month_security_states=len(months)*len(codes),
        evaluation_security_states=states,finite_scores_checked=finite_scores,independent_finite_lag_terms=lag_terms,
        min_available_lags=min(support),max_available_lags=max(support),score_max_error=max_score_error,
        unknown_reasons=dict(unknowns),native_IC_rows_checked=ic_rows,native_group_NAV_points_checked=nav_points,
        max_IC_error=max_ic,max_group_NAV_error=max_nav,primary_Registry_scores_exact_preflight_parity=True,
        old_native_MomRev_input_parity=read(out/'old_native_input_parity.json'),
        actual_account_benches=0,native_SDM_factor_disabled=True,independent_OOS=False,goal_complete=False)
    save(HERE/'independent_verification.json',result);print(result,flush=True)


if __name__=='__main__':main()
