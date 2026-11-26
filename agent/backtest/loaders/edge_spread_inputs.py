"""Native complete-session inputs for the author EDGE liquidity estimator."""
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from src.quantlib.vendor_bidask.edge import edge


def rolling_edge_spread(ohlc, decisions, *, window, event_mask=None):
    """Estimate spread at completed closes; never drop missing sessions.

    All OHLC must use one nominal share basis across the full window. The
    caller supplies known nonordinary event masks to exclude crossing windows.
    An estimate is not an observed quote or a funded transaction cost.
    """
    if not isinstance(ohlc,dict) or set(ohlc)!={'open','high','low','close'}:
        raise ValueError('Exactly four OHLC panels required')
    close=ohlc['close'];index=close.index;columns=close.columns
    if (not isinstance(index,pd.DatetimeIndex) or index.empty or index.tz is not None
            or not index.is_unique or not index.is_monotonic_increasing or not columns.is_unique
            or any(not frame.index.equals(index) or not frame.columns.equals(columns) for frame in ohlc.values())):
        raise ValueError('Exactly aligned unique ordered local OHLC axes required')
    if (isinstance(window,bool) or not isinstance(window,int) or window<3
            or not isinstance(decisions,pd.DatetimeIndex) or decisions.empty or decisions.tz is not None
            or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.isin(index).all()):
        raise ValueError('Window>=3 and ordered observed local decisions required')
    calendar=xcals.get_calendar('XNYS',start=index[0]-pd.Timedelta(days=7),end=index[-1]+pd.Timedelta(days=7))
    if not index.equals(calendar.sessions_in_range(index[0],index[-1])):
        raise ValueError('Complete XNYS session grid required')
    if event_mask is None:event_mask=pd.DataFrame(False,index=index,columns=columns)
    if (not event_mask.index.equals(index) or not event_mask.columns.equals(columns)
            or event_mask.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in event_mask.dtypes)):
        raise ValueError('Exactly aligned known boolean event mask required')
    values=np.stack([ohlc[name].to_numpy(dtype=float) for name in ['open','high','low','close']])
    opened,high,low,closed=values
    valid=np.isfinite(values).all(axis=0)&(values>0).all(axis=0)
    tolerance=high*1e-10
    valid &= (high>=low)&(opened<=high+tolerance)&(closed<=high+tolerance)&(opened>=low-tolerance)&(closed>=low-tolerance)
    estimates=pd.DataFrame(np.nan,index=decisions,columns=columns);coverage=[]
    for day in decisions:
        end=index.get_loc(day)+1;start=end-window
        if start<0:
            coverage.append(dict(decision=str(day.date()),status='incomplete_window',accepted=0));continue
        complete=valid[start:end].all(axis=0)&~event_mask.iloc[start:end].to_numpy().any(axis=0)
        for col in np.flatnonzero(complete):
            estimate=edge(*values[:,start:end,col],sign=False)
            if np.isfinite(estimate) and estimate>=0:estimates.loc[day,columns[col]]=estimate
        coverage.append(dict(decision=str(day.date()),status='ok',complete_valid_ohlc=int(valid[start:end].all(axis=0).sum()),
                             event_crossing=int(event_mask.iloc[start:end].to_numpy().any(axis=0).sum()),accepted=int(estimates.loc[day].notna().sum())))
    return dict(spread=estimates,coverage=coverage)
