"""Independent old-source endpoint/formula and actual native diagnostic audit."""
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal,localcontext
from pathlib import Path
import math

import exchange_calendars as xcals
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from common import HERE,ROOT,PARENT,read,save,sha
from prepare import panel


def main():
    assert not(HERE/'independent_verification.json').exists()
    p=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze.json');out=HERE/'runtime'
    for group in ['owner_hashes','input_hashes']:
        for name,digest in frozen[group].items():assert sha(name)==digest,name
    for group in ['raw_companyfacts_and_filings','old_snapshots']:
        for name,digest in p['source_inputs'][group].items():assert sha(name)==digest,name
    baseline=panel(p['inputs']['baseline']['path']);labels=panel(p['inputs']['labels']['path'])
    raw=panel(out/'raw.csv');older=panel(out/'older.csv');newer=panel(out/'newer.csv');native=read(out/'native_snapshots.json')
    originals={};events={}
    for name in p['source_inputs']['old_snapshots']:
        r=read(name);symbol=r['symbol']+'.US';originals[symbol]=r['snapshots'];events[symbol]=r['unit_events']
    counters=Counter();max_formula_error=0.;known=unknown=0
    for day in raw.index:
        period=day.to_period('M');a=older.index[older.index.to_period('M')==period-18][0];b=older.index[older.index.to_period('M')==period-6][0]
        for symbol in raw.columns:
            first=originals.get(symbol,{}).get(str(a.date()));last=originals.get(symbol,{}).get(str(b.date()))
            # The newly strict filing-date binding is permitted only to reject
            # old records;primary values may never relax old unknown sources.
            strict_first=native.get(symbol,{}).get(str(a.date()));strict_last=native.get(symbol,{}).get(str(b.date()))
            source_known=all(x and x['status']=='AVAILABLE_REPORTED_SHARES' for x in [first,last,strict_first,strict_last])
            crossing=[]
            if source_known:
                start=min(first['observation_date'],last['observation_date'])
                crossing=[e for e in events.get(symbol,[]) if start<=e['session']<=str(b.date())]
            source_known=bool(source_known and not crossing)
            if not source_known:
                assert pd.isna(older.at[day,symbol])and pd.isna(newer.at[day,symbol])and pd.isna(raw.at[day,symbol])
                unknown+=1;continue
            assert older.at[day,symbol]==float(first['value'])and newer.at[day,symbol]==float(last['value'])
            if pd.isna(baseline.at[day,symbol]):
                assert pd.isna(raw.at[day,symbol]);counters['baseline_ineligible_known_pairs']+=1;continue
            with localcontext()as ctx:
                ctx.prec=60;expected=float(-(Decimal(last['value'])/Decimal(first['value'])-1))
            error=abs(raw.at[day,symbol]-expected);assert error<=max(2e-15,abs(expected)*5e-15)
            max_formula_error=max(max_formula_error,error);known+=1
    assert known+unknown+counters['baseline_ineligible_known_pairs']==20790
    pd.testing.assert_frame_equal(panel(out/'matched_baseline.csv'),baseline.where(raw.notna()),check_exact=True)
    # Every finite target is tied to raw nominal-price endpoints, not inherited
    # total-return labels or a dividend/addback/holding-period substitution.
    prices=panel(HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv')
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2027-12-31');label_cells=0
    for day in labels.index:
        month=day.to_period('M')+1;end=cal.sessions_in_range(month.start_time,month.end_time.normalize())[-1].tz_localize(None)
        for symbol,value in labels.loc[day].dropna().items():
            expected=prices.at[end,symbol]/prices.at[day,symbol]-1
            assert abs(value-expected)<2e-15;label_cells+=1
    checked=[];ic_cells=group_cells=0;max_ic=max_group=0.
    for receipt in read(out/'factor_receipts.json')if(out/'factor_receipts.json').exists()else[]:
        folder=out/'diagnostics'/receipt['policy']/receipt['split']
        f=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True);y=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        actual_ic=panel(folder/'analysis/ic_series.csv').iloc[:,0];actual_nav=panel(folder/'analysis/group_equity.csv')
        nav=np.ones(5);ics=[]
        for day in f.index:
            names=[s for s in f.columns if pd.notna(f.at[day,s])and pd.notna(y.at[day,s])]
            fv=[f.at[day,s]for s in names];rv=[y.at[day,s]for s in names]
            value=float(spearmanr(fv,rv).statistic);error=abs(value-actual_ic.at[day]);assert error<5e-14
            max_ic=max(max_ic,error);ics.append(value);ic_cells+=1
            ordered=sorted(range(len(names)),key=lambda j:(fv[j],j));n=len(ordered)
            for g in range(5):
                values=[rv[ordered[i]]for i in range(n)if(i+1>=1+g*(n-1)/5 if g==0 else i+1>1+g*(n-1)/5)and i+1<=1+(g+1)*(n-1)/5]
                nav[g]*=1+math.fsum(values)/len(values)
                error=abs(nav[g]-actual_nav.at[day,f'Group_{g+1}']);assert error<3e-13
                max_group=max(max_group,error);group_cells+=1
        std=float(np.std(ics,ddof=1));mean=float(np.mean(ics))
        summary=dict(ic_mean=round(mean,6),ic_std=round(std,6),ir=round(mean/std,4),
            ic_positive_ratio=round(float((np.asarray(ics)>0).mean()),4),ic_count=len(ics))
        assert summary==read(folder/'analysis/ic_summary.json')
        checked.append(dict(policy=receipt['policy'],split=receipt['split'],independent_summary=summary))
    for group in ['owner_hashes','input_hashes']:
        for name,digest in frozen[group].items():assert sha(name)==digest,name
    save(HERE/'independent_verification.json',dict(verified_at=datetime.now(timezone.utc).isoformat(),
        target_decision_cells=20790,known_factor_cells=known,unknown_source_pair_cells=unknown,
        baseline_ineligible_known_pairs=counters['baseline_ineligible_known_pairs'],max_decimal_formula_error=max_formula_error,
        nominal_price_labels_verified=label_cells,actual_FA_calls=len(checked),IC_cells_checked=ic_cells,
        group_NAV_cells_checked=group_cells,max_IC_error=max_ic,max_group_NAV_error=max_group,
        diagnostics=checked,CSV_parser='Actual native defaultpandas parser',same_mask_baseline_exact=True,
        new_native_accounts=0,new_native_benches=0,goal_complete=False,independent_OOS=False))
    print('VERIFIED_SHARE_ISSUANCE',known,'factor cells',ic_cells,'IC',group_cells,'groupNAV',flush=True)


if __name__=='__main__':main()
