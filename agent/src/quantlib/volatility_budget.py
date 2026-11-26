"""Causal, unlevered exposure from completed market-return months."""
import numpy as np
import pandas as pd


def monthly_variance_budget(returns: pd.Series) -> pd.DataFrame:
    """Use the current month variance and the median of twelve earlier months.

    Input dates are complete local exchange sessions, as admitted by the
    market-data owner. Every day of a formation month must be finite and it
    must contain at least fifteen sessions. The result becomes available
    after that month's last session closes.
    """
    if (not isinstance(returns, pd.Series) or not isinstance(returns.index,pd.DatetimeIndex)
            or not len(returns) or returns.index.tz is not None
            or not returns.index.is_unique or not returns.index.is_monotonic_increasing):
        raise ValueError('Ordered and unique local daily ETF returns are required')
    periods = returns.index.to_period('M')
    months = pd.period_range(periods[0], periods[-1], freq='M')
    values = returns.astype(float)
    groups = values.where(np.isfinite(values) & values.gt(-1)).groupby(periods)
    count = groups.count()
    valid = count.eq(groups.size()) & count.ge(15)
    variance = groups.var(ddof=1).where(valid).reindex(months)
    variance = variance.where(np.isfinite(variance) & variance.gt(0))
    reference = variance.shift(1).rolling(12,min_periods=12).median()
    adaptive = 0.5 + 0.5 * reference.div(variance).clip(upper=1.)
    return pd.DataFrame(dict(variance=variance,reference=reference,adaptive=adaptive))


def prewindow_constant(adaptive: pd.Series, first_month: pd.Period) -> float:
    """Average only the twelve available multipliers before evaluation."""
    dates = pd.period_range(first_month-12,first_month-1,freq='M')
    history = adaptive.reindex(dates)
    if not (history.notna().all() and history.between(.5,1.).all()):
        raise ValueError('Twelve complete pre-window adaptive values are required')
    return float(history.mean())
