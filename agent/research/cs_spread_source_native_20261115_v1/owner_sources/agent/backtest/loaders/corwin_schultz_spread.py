"""Local strict observed-bar adaptation of the sourced high-low estimator.

Mathematical implementation only; no imported reference code, quoted spreads,
execution costs, stock selection or account-return simulation.
"""
import numpy as np
import pandas as pd
import exchange_calendars as xcals

def monthly_corwin_schultz(ohlc,volume,decisions,*,event_mask):
    """Monthly mean of nonnegative daily two-session range spread estimates.

    Implements the pinned OpenSourceAP SAS overnight adjustment and SPREAD_0.
    Strict public-data adaptation: no bid/ask-average inference or replacement
    of stale/bad ranges. Caller owns nominal units and source/event identity.
    """
    if not isinstance(ohlc,dict)or set(ohlc)!={'high','low','close'}:
        raise ValueError('Exactly high/low/close panels required')
    if not all(isinstance(x,pd.DataFrame)for x in [*ohlc.values(),volume]):
        raise ValueError('Price and volume panels required')
    close=ohlc['close'];index=close.index;columns=close.columns
    if (not isinstance(index,pd.DatetimeIndex)or index.empty or index.tz is not None
        or not index.is_unique or not index.is_monotonic_increasing
        or not index.equals(index.normalize())or not columns.is_unique
        or any(not x.index.equals(index)or not x.columns.equals(columns)for x in [*ohlc.values(),volume])):
        raise ValueError('Aligned ordered unique local session axes required')
    if (not isinstance(event_mask,pd.DataFrame)or not event_mask.index.equals(index)
        or not event_mask.columns.equals(columns)or event_mask.isna().any().any()
        or not all(pd.api.types.is_bool_dtype(t)for t in event_mask.dtypes)):
        raise ValueError('Aligned known Boolean event mask required')
    if (not isinstance(decisions,pd.DatetimeIndex)or decisions.empty or decisions.tz is not None
        or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.isin(index).all()):
        raise ValueError('Ordered observed local month-end decisions required')
    cal=xcals.get_calendar('XNYS',start=index[0].to_period('M').start_time-pd.Timedelta(days=7),
                          end=index[-1].to_period('M').end_time.normalize()+pd.Timedelta(days=7))
    if not index.equals(cal.sessions_in_range(index[0],index[-1])):
        raise ValueError('Complete XNYS session grid required')
    high,low,close=[ohlc[k].astype(float)for k in ['high','low','close']];volume=volume.astype(float)
    valid=np.isfinite(high)&np.isfinite(low)&np.isfinite(close)&np.isfinite(volume)
    valid &= low.gt(0)&close.gt(0)&volume.gt(0)&high.gt(low)&high.div(low).le(8)
    valid &= close.le(high+high*1e-10)&close.ge(low-high*1e-10)
    high=high.where(valid);low=low.where(valid);close=close.where(valid)
    previous=close.shift();shift=(previous-low).where(previous<low,0.)
    shift=(previous-high).where(previous>high,shift)
    adjusted_high=high+shift;adjusted_low=low+shift
    beta=np.log(adjusted_high/adjusted_low)**2+np.log(high.shift()/low.shift())**2
    both_high=adjusted_high.where(adjusted_high>=high.shift(),high.shift())
    both_low=adjusted_low.where(adjusted_low<=low.shift(),low.shift())
    gamma=np.log(both_high/both_low)**2;constant=3-2*np.sqrt(2)
    alpha=(np.sqrt(2*beta)-np.sqrt(beta))/constant-np.sqrt(gamma/constant)
    daily=2*np.tanh(alpha/2)
    pairs=valid&valid.shift(fill_value=False)
    daily=daily.where(pairs&np.isfinite(daily));daily_zero=daily.clip(lower=0)
    result=pd.DataFrame(np.nan,index=decisions,columns=columns);coverage=[]
    for day in decisions:
        month=day.to_period('M');expected=cal.sessions_in_range(month.start_time,month.end_time.normalize())
        if day!=expected[-1]:raise ValueError('Completed XNYS month end required')
        observed=index[index.to_period('M')==month]
        if not observed.equals(expected):
            coverage.append(dict(decision=str(day.date()),accepted=0,reason='incomplete_source_month'));continue
        start=index.get_loc(expected[0]);source=index[max(0,start-1):index.get_loc(day)+1]
        no_events=~event_mask.loc[source].any()
        counts=daily.loc[expected].notna().sum();mean=daily_zero.loc[expected].mean()
        result.loc[day]=mean.where(counts.ge(12)&no_events)
        coverage.append(dict(decision=str(day.date()),accepted=int(result.loc[day].notna().sum()),event_crossing=int((~no_events).sum()),min_pairs=int(counts.min()),max_pairs=int(counts.max()),negative_daily_estimates=int(daily.loc[expected].lt(0).sum().sum()),reason='source_month_checked'))
    return dict(spread=result,daily_spread=daily,daily_spread_zero=daily_zero,coverage=coverage)
