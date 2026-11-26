"""Independent AR2 spread measurement on strict observed HLC/volume inputs.

No quoted spreads, cost replacement, stock ranking or account simulation.
"""
import numpy as np
import pandas as pd
import exchange_calendars as xcals


def monthly_ar2_spread(ohlc, volume, decisions, *, event_mask):
    """Monthly mean of daily sqrt(max(AR2 squared spread,0)), by right endpoint.

    Local public-data admission requires at least12 complete valid pairs and
    excludes event-crossing months. Bad bars are never carried or replaced.
    """
    if not isinstance(ohlc, dict) or set(ohlc) != {'high', 'low', 'close'}:
        raise ValueError('Exactly high/low/close panels required')
    if not all(isinstance(x, pd.DataFrame) for x in [*ohlc.values(), volume]):
        raise ValueError('Price and volume panels required')
    index = ohlc['close'].index; columns = ohlc['close'].columns
    if (not isinstance(index, pd.DatetimeIndex) or index.empty or index.tz is not None
            or index.hasnans or not index.is_unique or not index.is_monotonic_increasing
            or not index.equals(index.normalize()) or not len(columns) or not columns.is_unique
            or any(not x.index.equals(index) or not x.columns.equals(columns)
                   for x in [*ohlc.values(), volume])):
        raise ValueError('Aligned ordered unique local session axes required')
    if (not isinstance(event_mask, pd.DataFrame) or not event_mask.index.equals(index)
            or not event_mask.columns.equals(columns) or event_mask.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(t) for t in event_mask.dtypes)):
        raise ValueError('Aligned known Boolean event mask required')
    if (not isinstance(decisions, pd.DatetimeIndex) or decisions.empty or decisions.tz is not None
            or decisions.hasnans or not decisions.is_unique or not decisions.is_monotonic_increasing
            or not decisions.isin(index).all()):
        raise ValueError('Ordered observed local month-end decisions required')
    calendar = xcals.get_calendar('XNYS',
        start=index[0].to_period('M').start_time-pd.Timedelta(days=7),
        end=index[-1].to_period('M').end_time.normalize()+pd.Timedelta(days=7))
    if not index.equals(calendar.sessions_in_range(index[0], index[-1])):
        raise ValueError('Complete XNYS session grid required')
    high, low, close = [ohlc[k].astype(float) for k in ['high', 'low', 'close']]
    volume = volume.astype(float)
    valid = np.isfinite(high) & np.isfinite(low) & np.isfinite(close) & np.isfinite(volume)
    valid &= high.gt(0) & low.gt(0) & close.gt(0) & volume.gt(0) & high.gt(low)
    valid &= close.le(high+high*1e-10) & close.ge(low-high*1e-10)
    with np.errstate(divide='ignore', invalid='ignore'):
        eta = (np.log(high.where(valid))+np.log(low.where(valid)))/2
        log_close = np.log(close.where(valid))
    previous_close = log_close.shift(1)
    squared = 4*(previous_close-eta.shift(1))*(previous_close-eta)
    pairs = valid & valid.shift(1, fill_value=False)
    squared = squared.where(pairs & np.isfinite(squared))
    daily = np.sqrt(squared.clip(lower=0))
    result = pd.DataFrame(np.nan, index=decisions, columns=columns)
    coverage = []
    for day in decisions:
        month = day.to_period('M')
        expected = calendar.sessions_in_range(month.start_time, month.end_time.normalize())
        if day != expected[-1]:
            raise ValueError('Completed XNYS month end required')
        observed = index[index.to_period('M') == month]
        if not observed.equals(expected):
            coverage.append(dict(decision=str(day.date()), accepted=0,
                                 reason='incomplete_source_month'))
            continue
        start = index.get_loc(expected[0])
        source = index[max(0, start-1):index.get_loc(day)+1]
        no_events = ~event_mask.loc[source].any()
        counts = squared.loc[expected].notna().sum()
        result.loc[day] = daily.loc[expected].mean().where(counts.ge(12) & no_events)
        coverage.append(dict(decision=str(day.date()), accepted=int(result.loc[day].notna().sum()),
            event_crossing=int((~no_events).sum()), min_pairs=int(counts.min()), max_pairs=int(counts.max()),
            negative_daily_squared_estimates=int(squared.loc[expected].lt(0).sum().sum()),
            zero_daily_estimates=int(daily.loc[expected].eq(0).sum().sum()), reason='source_month_checked'))
    return dict(spread=result, daily_squared_spread=squared, daily_spread=daily, coverage=coverage)
