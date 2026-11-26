"""Strict completed-calendar input contract for the monthly MomRev characteristic."""
import numpy as np
import pandas as pd

from backtest.loaders.cboe_vix import _calendar


def momrev_monthly_inputs(price, blocked, decisions, eligible):
    calendar = _calendar(price.index)
    if not price.columns.is_unique or price.empty:
        raise ValueError("Unique nonempty price axes required")
    if not blocked.index.equals(price.index) or not blocked.columns.equals(price.columns):
        raise ValueError("Aligned event boundary panel required")
    if blocked.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in blocked.dtypes):
        raise ValueError("Known boolean nonordinary events required")
    if not isinstance(decisions, pd.DatetimeIndex) or decisions.empty or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.isin(price.index).all():
        raise ValueError("Unique ordered observed decisions required")
    if not eligible.index.equals(decisions) or not eligible.columns.equals(price.columns) or eligible.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in eligible.dtypes):
        raise ValueError("Boolean as-of eligibility with aligned axes required")
    months = pd.period_range(price.index[0].to_period("M"), price.index[-1].to_period("M"), freq="M")
    monthly = pd.DataFrame(np.nan, index=months, columns=price.columns)
    events = pd.DataFrame(False, index=months, columns=price.columns)
    ends = {}
    for month in months:
        sessions = calendar.sessions_in_range(month.start_time, month.end_time.normalize())
        ends[month] = sessions[-1]
        values = price.reindex(sessions).to_numpy(dtype=float)
        complete = np.isfinite(values).all(axis=0) & (values > 0).all(axis=0)
        monthly.loc[month] = np.where(complete, values[-1], np.nan)
        # Outside supplied history cannot certify an event-free complete month.
        events.loc[month] = blocked.reindex(sessions, fill_value=True).any(axis=0)
    periods = decisions.to_period("M")
    if any(day != ends[month] for day, month in zip(decisions, periods, strict=True)):
        raise ValueError("Actual complete exchange month-end decisions required")
    returns = monthly.div(monthly.shift(1)).sub(1)
    short = (1. + returns.shift(1)).rolling(5, min_periods=5).apply(np.prod, raw=True).sub(1)
    old = (1. + returns.shift(13)).rolling(24, min_periods=24).apply(np.prod, raw=True).sub(1)
    # This is a local identity/unit guard across the full37 prior calendar
    # months, including the deliberately untraded gap between the two windows.
    event_free = events.shift(1).rolling(37, min_periods=37).sum().eq(0)
    def align(frame):
        selected = frame.reindex(periods).copy(); selected.index = decisions
        return selected
    panel = dict(close=align(monthly), momrev_short_momentum=align(short),
                 momrev_old_momentum=align(old), selection_eligible=eligible & align(event_free))
    return dict(panel=panel, monthly_close=monthly, monthly_return=returns, event_free=event_free,
                monthly_events=events)


def offseason_monthly_inputs(price, blocked, decisions, eligible):
    """Reuse complete-month ownership for nonseasonal years2–5 reversal.

    This local price-only input does not fill missing returns. An existing
    nonordinary boundary anywhere from the oldest potential return endpoint
    through the decision prevents blending earlier identities into a signal.
    Missing pre-cache history remains absent, not an event-free certification.
    """
    base = momrev_monthly_inputs(price, blocked, decisions, eligible)
    calendar = _calendar(price.index)
    months = base['monthly_close'].index
    ends = pd.DatetimeIndex([calendar.sessions_in_range(m.start_time, m.end_time.normalize())[-1] for m in months])
    returns = base['monthly_return'].where(~base['monthly_events'])
    # Source's last candidate lag59 is excluded as a same-calendar-month lag,
    # so58 is the oldest possible retained endpoint (59 rows through today).
    clear = base['monthly_events'].astype(int).rolling(59, min_periods=1).sum().eq(0)
    def dated(frame):
        result = frame.copy(); result.index = ends
        return result
    panel = dict(close=dated(base['monthly_close']), offseason_monthly_return=dated(returns),
                 offseason_identity_clear=dated(clear),
                 selection_eligible=eligible.reindex(index=ends, fill_value=False))
    return dict(panel=panel, monthly_close=base['monthly_close'], monthly_return=returns,
                monthly_events=base['monthly_events'], identity_clear=clear)
