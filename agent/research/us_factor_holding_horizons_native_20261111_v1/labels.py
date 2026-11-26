"""Forward label preparation only; no orders, holdings or account returns."""
import numpy as np
import pandas as pd


def labels_at_horizon(one_month,ends,months):
    if not isinstance(months,int) or isinstance(months,bool) or months<1:
        raise ValueError('Positive whole-month horizon required')
    dates=one_month.index
    if not isinstance(dates,pd.DatetimeIndex) or not dates.is_unique or not dates.is_monotonic_increasing or not ends.index.equals(dates):
        raise ValueError('Unique sorted exact decision axes required')
    periods=dates.to_period('M')
    if any(b-a!=1 for a,b in zip(periods.asi8[:-1],periods.asi8[1:])):
        raise ValueError('Consecutive complete monthly observations required')
    if ends.isna().any() or not all(e>d and e.to_period('M')==d.to_period('M')+1 for d,e in zip(dates,ends)):
        raise ValueError('Each original label must mature in its next calendar month')
    if np.isinf(one_month.to_numpy()).any() or (one_month<-1).any().any():
        raise ValueError('Finite-or-unknown arithmetic return labels required')
    n=max(0,len(dates)-months+1);index=dates[:n]
    if months==1:return one_month.copy(),ends.copy()
    output=pd.DataFrame(np.nan,index=index,columns=one_month.columns);mature=pd.Series(pd.NaT,index=index,dtype='datetime64[ns]')
    for i in range(n):
        window=one_month.iloc[i:i+months]
        output.iloc[i]=((1+window).prod(min_count=months)-1).where(window.notna().all())
        mature.iloc[i]=ends.iloc[i+months-1]
    return output,mature


def phase_dates(dates,ends,months,phase):
    if not 0<=phase<months:raise ValueError('Invalid fixed phase')
    chosen=dates[phase::months]
    assert all(ends.loc[left]<=right for left,right in zip(chosen[:-1],chosen[1:])), 'Overlapping labels within a diagnostic phase'
    return chosen
