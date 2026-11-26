"""Complete-session inputs for a two-calendar-month-lag dollar-volume feature.

Local strict public-data adaptation of OpenSourceAP DolVol. Monthly total share
volume times the month-end nominal price is intentionally not sum(price*volume).
The latter is a different characteristic. This module produces no account PnL.
"""
import numpy as np
import pandas as pd
import exchange_calendars as xcals


def lagged_monthly_dollar_volume(close, volume, decisions, *, event_mask):
    """At completed XNYS month ends, use month m-2, never the last two rows.

    Prices and volumes must have coherent contemporaneous nominal share units
    and one quote currency. Missing/zero source observations and known
    nonordinary events invalidate that asset's source month. The caller owns
    source identity, units, event completeness and historical-vintage admission.
    """
    if not isinstance(close,pd.DataFrame) or not isinstance(volume,pd.DataFrame):
        raise ValueError('Price and volume panels required')
    index=close.index;columns=close.columns
    if (not isinstance(index,pd.DatetimeIndex) or index.empty or index.tz is not None
        or not index.is_unique or not index.is_monotonic_increasing
        or not index.equals(index.normalize()) or not columns.is_unique
        or not volume.index.equals(index) or not volume.columns.equals(columns)):
        raise ValueError('Aligned unique ordered local session axes required')
    if (not isinstance(event_mask,pd.DataFrame) or not event_mask.index.equals(index)
        or not event_mask.columns.equals(columns) or event_mask.isna().any().any()
        or not all(pd.api.types.is_bool_dtype(t)for t in event_mask.dtypes)):
        raise ValueError('Aligned known Boolean event mask required')
    if (not isinstance(decisions,pd.DatetimeIndex) or decisions.empty
        or decisions.tz is not None or not decisions.is_unique
        or not decisions.is_monotonic_increasing or not decisions.isin(index).all()):
        raise ValueError('Ordered observed local month-end decisions required')
    calendar=xcals.get_calendar('XNYS',start=index[0].to_period('M').start_time-pd.Timedelta(days=7),
                               end=index[-1].to_period('M').end_time.normalize()+pd.Timedelta(days=7))
    if not index.equals(calendar.sessions_in_range(index[0],index[-1])):
        raise ValueError('Complete XNYS session grid required')
    result=pd.DataFrame(np.nan,index=decisions,columns=columns);coverage=[]
    for day in decisions:
        month=day.to_period('M')
        current=calendar.sessions_in_range(month.start_time,month.end_time.normalize())
        if day!=current[-1]:raise ValueError('Completed XNYS month end required')
        source=month-2
        if source<index[0].to_period('M'):
            coverage.append(dict(decision=str(day.date()),source_month=str(source),accepted=0,reason='incomplete_source_calendar'))
            continue
        expected=calendar.sessions_in_range(source.start_time,source.end_time.normalize())
        observed=index[index.to_period('M')==source]
        if not observed.equals(expected):
            coverage.append(dict(decision=str(day.date()),source_month=str(source),accepted=0,reason='incomplete_source_calendar'))
            continue
        prices=close.loc[expected].astype(float);shares=volume.loc[expected].astype(float)
        complete=(np.isfinite(prices)&prices.gt(0)&np.isfinite(shares)&shares.gt(0)).all()
        complete &= ~event_mask.loc[expected].any()
        amount=shares.sum(min_count=len(expected))*prices.iloc[-1]
        result.loc[day]=amount.where(complete&np.isfinite(amount)&amount.gt(0))
        coverage.append(dict(decision=str(day.date()),source_month=str(source),accepted=int(result.loc[day].notna().sum()),reason='source_month_checked'))
    return dict(lagged_dollar_volume=result,coverage=coverage)
