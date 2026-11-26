"""Independent input products, actual FA curves and isolated SQLite readback."""
from collections import Counter
from math import fsum,prod
import sqlite3

import exchange_calendars as xcals
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from common import HERE,read,sha,save


def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    freeze=read(HERE/'implementation_freeze.json')
    for p,h in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(p)==h,p
    protocol=read(HERE/'protocol.json');out=HERE/'runtime/analysis';p=protocol['inputs']
    for path,h in read(out/'additional_input_hashes.json').items():assert sha(path)==h,path
    price=panel(p['price']);blocked=panel(p['nonordinary']);baseline=panel(p['baseline'])
    raw=panel(out/'raw.csv');nominal={k:panel(out/('nominal_'+k+'.csv'))for k in ['open','high','low','close']}
    assert raw.index.equals(baseline.index)and raw.columns.equals(baseline.columns)
    cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2026-11-01')
    states=accepted=terms=0;max_error=0.;unknowns=Counter()
    for day in raw.index:
        month=day.to_period('M');sessions=cal.sessions_in_range(month.start_time,month.end_time.normalize())
        assert sessions[-1]==day
        previous=cal.previous_session(sessions[0]);positions=price.index.get_indexer(sessions)
        assert previous in price.index and (positions>0).all()
        for symbol in raw.columns:
            states+=1;expected=None
            if pd.isna(baseline.at[day,symbol]):unknowns['baseline_ineligible']+=1
            elif blocked.loc[previous:day,symbol].any():unknowns['nonordinary_boundary']+=1
            else:
                gross=[]
                for session,offset in zip(sessions,positions,strict=True):
                    o,h,l,c=[nominal[k].at[session,symbol]for k in ['open','high','low','close']]
                    now,before=price.at[session,symbol],price.iloc[offset-1][symbol]
                    values=[o,h,l,c,now,before]
                    if not all(np.isfinite(v)and v>0 for v in values):break
                    tolerance=abs(h)*1e-10
                    if h<l or min(o,c)<l-tolerance or max(o,c)>h+tolerance:break
                    gross.append((now/before)/(c/o))
                if len(gross)==len(sessions):expected=prod(gross)-1
                else:unknowns['incomplete_or_invalid_quote_month']+=1
            actual=raw.at[day,symbol]
            if expected is None:assert pd.isna(actual),(day,symbol)
            else:
                error=abs(actual-expected);assert error<2e-12,(day,symbol,error)
                max_error=max(max_error,error);accepted+=1;terms+=len(sessions)
    result=read(HERE/'screen_results.json')
    assert states==20790 and accepted==result['raw_finite_cells']==20360
    assert sha(out/'raw.csv')==read(HERE/'technical_preflight/sparse_future_correction.json')['primary_raw_sha256']
    ic_rows=nav_points=0;max_ic=max_nav=0.
    for split in ['all','first_half','second_half']:
        folder=out/'diagnostics'/split;f=panel(folder/'factor.csv');r=panel(folder/'returns.csv')
        observed_ic=panel(folder/'analysis/ic_series.csv');observed_nav=panel(folder/'analysis/group_equity.csv');levels=np.ones(5)
        for day in f.index:
            valid=[s for s in f if np.isfinite(f.at[day,s])and np.isfinite(r.at[day,s])]
            ic=spearmanr([f.at[day,s]for s in valid],[r.at[day,s]for s in valid]).statistic
            error=abs(float(observed_ic.loc[day].iloc[0])-ic);assert error<1e-12;max_ic=max(max_ic,error);ic_rows+=1
            ordered=sorted(valid,key=lambda s:f.at[day,s]);groups=[[]for _ in range(5)]
            for rank,symbol in enumerate(ordered,1):groups[min(4,max(0,(5*(rank-1)-1)//(len(ordered)-1)))].append(symbol)
            levels*=1+np.array([fsum(float(r.at[day,s])for s in group)/len(group)for group in groups])
            error=float(np.max(np.abs(levels-observed_nav.loc[day].to_numpy())));assert error<1e-12
            max_nav=max(max_nav,error);nav_points+=5
    assert ic_rows==84 and nav_points==420
    artifact=read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True)as db:
        status=db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]
        count=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
        assert status=='disabled'and count==0
    assert result['actual_factor_analysis_calls']==3 and not result['conditional_account_admission']
    assert not result['predictive_gate']and result['accounts']==result['benches']==0
    for path,h in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(path)==h,path
    save(HERE/'independent_verification.json',dict(stock_decision_states_checked=states,finite_products_checked=accepted,
        independent_daily_gross_terms=terms,maximum_score_error=max_error,unknown_reasons=dict(unknowns),
        primary_score_bytes_unchanged_after_technical_fix=True,actual_IC_rows_verified=ic_rows,
        maximum_IC_error=max_ic,actual_group_NAV_points_verified=nav_points,maximum_group_NAV_error=max_nav,
        overlapping_all_and_halves_not_independent_samples=True,isolated_SQLite_status=status,actual_bench_rows=count,
        accounts=0,goal_complete=False,production_eligible=False))
    print('INDEPENDENT_OVERNIGHT_VERIFIED',states,accepted,terms,ic_rows,nav_points,'bench_rows',count,flush=True)


if __name__=='__main__':main()
