"""Causal price-unit MA inputs for a local Han/Zhou/Zhu method adaptation.

No allocation, funded return or account state is computed here. Labels are
explicit next-calendar-month split-unit price changes, not CRSP total returns.
"""
import numpy as np
import pandas as pd
import exchange_calendars as xcals

TREND_HORIZONS = (3, 5, 10, 20, 50, 100, 200, 400, 600, 800, 1000)


def trend_monthly_inputs(nominal_close, splits, nonordinary):
    """Retain complete session/month grids and source partial observed prefixes.

    A pure share split rescales the causal price index from its effective
    session. A crossed nonordinary event or an internal missing bar makes the
    entire affected window unknown; neither sessions nor months are compressed.
    """
    daily = nominal_close.index
    columns = nominal_close.columns
    if (not isinstance(daily, pd.DatetimeIndex) or daily.empty or daily.tz is not None
            or not daily.is_unique or not daily.is_monotonic_increasing or not columns.is_unique):
        raise ValueError('Unique ordered local session and instrument axes required')
    cal = xcals.get_calendar('XNYS', start=daily[0]-pd.Timedelta(days=40), end=daily[-1]+pd.Timedelta(days=40))
    if not daily.equals(cal.sessions_in_range(daily[0], daily[-1])):
        raise ValueError('Complete XNYS session grid required')
    factors = np.ones(nominal_close.shape)
    blocked = np.zeros(nominal_close.shape, dtype=np.int64)
    seen = set()
    for event in splits:
        symbol, stamp = event['symbol'], pd.Timestamp(event['date'])
        ratio = event['ratio']
        if (symbol not in columns or stamp.tz is not None or stamp != stamp.normalize()
                or type(ratio) not in {float, int} or not np.isfinite(ratio) or ratio <= 0
                or not event.get('source') or (symbol, stamp) in seen):
            raise ValueError('Unique sourced positive pure-share splits required')
        seen.add((symbol, stamp))
        if daily[0] <= stamp <= daily[-1]:
            factors[daily.searchsorted(stamp), columns.get_loc(symbol)] *= ratio
    for event in nonordinary:
        symbol, stamp = event['symbol'], pd.Timestamp(event['date'])
        if symbol not in columns or stamp.tz is not None or stamp != stamp.normalize() or not event.get('source'):
            raise ValueError('Sourced local nonordinary-event dates required')
        if daily[0] <= stamp <= daily[-1]:
            blocked[daily.searchsorted(stamp), columns.get_loc(symbol)] = 1
    cumulative = np.cumprod(factors, axis=0)
    raw = nominal_close.to_numpy(dtype=float)
    price = np.where(np.isfinite(raw) & (raw > 0), raw, np.nan) * cumulative
    if np.any(~np.isfinite(cumulative)) or np.any(cumulative <= 0) or np.any(np.isinf(price)):
        raise ValueError('Nonfinite split-unit price index')
    block_sum = np.cumsum(blocked, axis=0)
    bad_sum = np.cumsum(~np.isfinite(price), axis=0)
    periods = daily.to_period('M')
    ends = [i for i in range(len(daily)) if i == len(daily)-1 or periods[i+1] != periods[i]]
    # A truncated live month must not masquerade as its completed month end.
    ends = [i for i in ends if daily[i] == cal.sessions_in_range(periods[i].start_time, periods[i].end_time.normalize())[-1]]
    monthly = daily[ends]
    if monthly.empty:
        raise ValueError('At least one completed calendar month required')
    features = {length: pd.DataFrame(np.nan, index=monthly, columns=columns) for length in TREND_HORIZONS}
    lengths = {length: pd.DataFrame(0, index=monthly, columns=columns) for length in TREND_HORIZONS}
    for j in range(len(columns)):
        observed = np.flatnonzero(np.isfinite(price[:, j]))
        if not len(observed):
            continue
        first = observed[0]
        for row, stop in enumerate(ends):
            if stop < first or not np.isfinite(price[stop, j]):
                continue
            for length in TREND_HORIZONS:
                start = max(first, stop-length+1)
                lengths[length].iat[row, j] = stop-start+1
                # Events at the first bar do not cross this price-only window.
                if (block_sum[stop, j]-block_sum[start, j] or
                        bad_sum[stop, j]-bad_sum[start, j] or not np.isfinite(price[start, j])):
                    continue
                values = np.ascontiguousarray(price[start:stop+1, j])
                features[length].iat[row, j] = float(values.mean()/price[stop, j])
    eligible = pd.DataFrame(np.isfinite(raw[ends]) & (raw[ends] >= 5), index=monthly, columns=columns)
    labels = pd.DataFrame(np.nan, index=monthly, columns=columns)
    label_ends = pd.Series(pd.NaT, index=monthly, dtype='datetime64[ns]')
    for row in range(len(ends)-1):
        if monthly[row+1].to_period('M') != monthly[row].to_period('M')+1:
            raise ValueError('Missing complete calendar month cannot be compressed')
        start, stop = ends[row:row+2]
        valid = (eligible.iloc[row].to_numpy() & eligible.iloc[row+1].to_numpy()
                 & (block_sum[stop]-block_sum[start] == 0) & (bad_sum[stop]-bad_sum[start] == 0))
        result = price[stop]/price[start]-1
        labels.iloc[row] = np.where(valid & np.isfinite(result), result, np.nan)
        label_ends.iloc[row] = monthly[row+1]
    return dict(features=features, observed_lengths=lengths, labels=labels, label_ends=label_ends,
                eligible=eligible, nominal_month_close=nominal_close.iloc[ends].copy(),
                split_unit_month_close=pd.DataFrame(price[ends], index=monthly, columns=columns))
