"""Independent input math for pinned TuringTrader v1 EMA-RSI rules.

This is not Wilder RSI. No third-party source is copied or executed. The
published v1 method uses price differences and EMA alpha=2/(n+1). Native
account costs, entitlements, fills and NAV are outside this input module.
"""
import exchange_calendars as xcals
import numpy as np
import pandas as pd


def source_ema_rsi2(close, blocked=None):
    """Zero delta/EMA seeds per contiguous valid segment; gaps never pad."""
    raw = close.to_numpy(dtype=float)
    if blocked is None:
        blocked = pd.DataFrame(False, index=close.index, columns=close.columns)
    if (not blocked.index.equals(close.index) or not blocked.columns.equals(close.columns)
            or blocked.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(d) for d in blocked.dtypes)):
        raise ValueError('Aligned known boolean nonordinary mask required')
    up = np.zeros(raw.shape[1]); down = up.copy(); count = np.zeros(raw.shape[1], dtype=int)
    previous = np.full(raw.shape[1], np.nan)
    result = np.full(raw.shape, np.nan); lengths = np.zeros(raw.shape, dtype=int)
    for t in range(len(raw)):
        current = raw[t]; valid = np.isfinite(current) & (current > 0)
        restart = valid & (~np.isfinite(previous) | blocked.iloc[t].to_numpy())
        delta = np.where(valid & ~restart, current - previous, 0.)
        up = np.where(restart, 0., up + (2 / 3) * (np.maximum(delta, 0) - up))
        down = np.where(restart, 0., down + (2 / 3) * (np.maximum(-delta, 0) - down))
        count = np.where(valid, np.where(restart, 1, count + 1), 0)
        result[t] = np.where(valid, 100 - 100 / (1 + up / np.maximum(1e-10, down)), np.nan)
        lengths[t] = count
        previous = np.where(valid, current, np.nan)
    return (pd.DataFrame(result, index=close.index, columns=close.columns),
            pd.DataFrame(lengths, index=close.index, columns=close.columns))


def connors_daily_inputs(nominal_close, splits, nonordinary):
    dates, columns = nominal_close.index, nominal_close.columns
    if (not isinstance(dates, pd.DatetimeIndex) or dates.empty or dates.tz is not None
            or dates.hasnans or not dates.is_unique or not dates.is_monotonic_increasing
            or not dates.equals(dates.normalize()) or not columns.is_unique):
        raise ValueError('Unique ordered local date/instrument axes required')
    calendar = xcals.get_calendar('XNYS', start=dates[0]-pd.Timedelta(days=14), end=dates[-1]+pd.Timedelta(days=14))
    if not dates.equals(calendar.sessions_in_range(dates[0], dates[-1])):
        raise ValueError('Complete XNYS session grid required')
    ratios = np.ones(nominal_close.shape); blocked = pd.DataFrame(False, index=dates, columns=columns)
    seen = set()
    for event in splits + nonordinary:
        symbol, day = event['symbol'], pd.Timestamp(event['date'])
        if symbol not in columns or day.tz is not None or day != day.normalize() or not event.get('source'):
            raise ValueError('Sourced local unit events required')
    for event in splits:
        symbol, day, ratio = event['symbol'], pd.Timestamp(event['date']), event['ratio']
        if ((symbol, day) in seen or type(ratio) not in {float, int}
                or not np.isfinite(ratio) or ratio <= 0):
            raise ValueError('Unique positive pure-share ratios required')
        seen.add((symbol, day))
        if dates[0] <= day <= dates[-1]:
            ratios[dates.searchsorted(day), columns.get_loc(symbol)] *= ratio
    for event in nonordinary:
        day = pd.Timestamp(event['date'])
        if dates[0] <= day <= dates[-1]:
            blocked.iloc[dates.searchsorted(day), columns.get_loc(event['symbol'])] = True
    raw = nominal_close.to_numpy(dtype=float)
    price = np.where(np.isfinite(raw) & (raw > 0), raw, np.nan) * np.cumprod(ratios, axis=0)
    if np.isinf(price).any():
        raise ValueError('Nonfinite split-unit price index')
    price = pd.DataFrame(price, index=dates, columns=columns)
    rsi, support = source_ema_rsi2(price, blocked)
    known = support.ge(200)
    rsi = rsi.where(known)
    sma = price.rolling(200, min_periods=200).mean().where(known)
    return dict(price=price, source_rsi2=rsi, source_previous_rsi2=rsi.shift(1),
                sma200=sma, support=support, nonordinary=blocked,
                entry_eligible=nominal_close.ge(5) & known,
                above_ma200=price.gt(sma).where(known))
