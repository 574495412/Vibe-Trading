"""Independent math for the pinned TuringTrader weekly-rotation C variant."""

import numpy as np
import pandas as pd

from backtest.loaders.cboe_vix import _calendar


def weekly_rotation_inputs(price, nominal, blocked, spy_close):
    """Causal split-unit stock prices; no account simulation or future labels.

    Source Momentum(200) is log(P/P[-200])/200. Source RSI(3) uses price
    differences and EMA alpha=.5,not Wilder. Restart after gaps/nonordinary
    boundaries and require201contiguous observations,a local admission guard.
    """
    _calendar(price.index)
    if not price.columns.is_unique or price.empty:
        raise ValueError("Unique nonempty stock axes required")
    for other in (nominal, blocked):
        if not other.index.equals(price.index) or not other.columns.equals(price.columns):
            raise ValueError("Aligned nominal and event inputs required")
    if blocked.isna().any().any() or not all(pd.api.types.is_bool_dtype(d) for d in blocked.dtypes):
        raise ValueError("Known boolean nonordinary boundaries required")
    if not isinstance(spy_close, pd.Series) or not spy_close.index.equals(price.index):
        raise ValueError("Complete aligned benchmark series required")
    raw = price.to_numpy(dtype=float)
    up = np.zeros(raw.shape[1])
    down = up.copy()
    count = np.zeros(raw.shape[1], dtype=int)
    previous = np.full(raw.shape[1], np.nan)
    rsi = np.full(raw.shape, np.nan)
    support = np.zeros(raw.shape, dtype=int)
    for t, current in enumerate(raw):
        valid = np.isfinite(current) & (current > 0)
        restart = valid & (~np.isfinite(previous) | blocked.iloc[t].to_numpy())
        delta = np.where(valid & ~restart, current - previous, 0.0)
        up = np.where(restart, 0.0, up + 0.5 * (np.maximum(delta, 0.0) - up))
        down = np.where(restart, 0.0, down + 0.5 * (np.maximum(-delta, 0.0) - down))
        count = np.where(valid, np.where(restart, 1, count + 1), 0)
        rsi[t] = np.where(valid, 100.0 - 100.0 / (1.0 + up / np.maximum(1e-10, down)), np.nan)
        support[t] = count
        previous = np.where(valid, current, np.nan)
    support = pd.DataFrame(support, index=price.index, columns=price.columns)
    known = support.ge(201)
    momentum = np.log(price / price.shift(200)).where(known) / 200.0
    rsi = pd.DataFrame(rsi, index=price.index, columns=price.columns).where(known)
    eligible = known & np.isfinite(nominal) & nominal.ge(5.0)
    spy = spy_close.where(np.isfinite(spy_close) & spy_close.gt(0))
    ma = spy.rolling(200, min_periods=200).mean()
    market = spy.gt(0.98 * ma).where(ma.notna() & spy.notna())
    return dict(
        momentum200=momentum.where(eligible),
        source_rsi3=rsi.where(eligible),
        support=support,
        market_allowed=market,
        spy_sma200=ma,
    )


def weekly_wrap_calendar(sessions, start, end):
    """Prior close/next actual open whenever the weekday wraps,including holidays."""
    _calendar(sessions)
    decisions, executions = [], []
    for before, after in zip(sessions[:-1], sessions[1:], strict=True):
        if pd.Timestamp(start) <= after <= pd.Timestamp(end) and after.weekday() < before.weekday():
            decisions.append(before.date().isoformat())
            executions.append(after.date().isoformat())
    return dict(decisions=decisions, executions=executions)
