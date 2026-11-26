"""Completed-session price relatives for the native CORN allocation extension.

Callers load immutable full-grid inputs through ``load_hrp_history``. This
adapter preserves unknown history and never computes targets or account NAV.
"""
import numpy as np
import pandas as pd

from backtest.loaders.cboe_vix import _calendar


def correlation_relative_history(price, events, symbols, as_of):
    """All actual adjacent-close ratios through a completed decision session.

    The first row stays NaN. Missing/nonpositive/nonfinite prices invalidate
    both adjacent ratios as appropriate; an event flag invalidates only that
    session's ratio. The current five-ratio query must be complete. Earlier
    unknowns remain on the original calendar for complete-pattern screening.
    """
    if (not isinstance(price, pd.DataFrame) or price.empty
            or not isinstance(events, pd.DataFrame)
            or not price.columns.is_unique
            or not price.index.equals(events.index)
            or not price.columns.equals(events.columns)):
        raise ValueError('Exact aligned CORN price/event axes required')
    _calendar(price.index)
    if not all(pd.api.types.is_bool_dtype(dtype) for dtype in events.dtypes):
        raise ValueError('Known boolean CORN event history required')
    if isinstance(symbols, (str, bytes)):
        raise ValueError('Distinct selected CORN asset labels required')
    try:
        names = list(symbols)
    except TypeError:
        raise ValueError('Distinct selected CORN asset labels required') from None
    if (not names or not all(isinstance(s, str) and s for s in names)
            or len(set(names)) != len(names)
            or not set(names) <= set(price.columns)):
        raise ValueError('Distinct selected CORN asset labels required')
    names.sort()
    day = pd.Timestamp(as_of)
    if pd.isna(day) or day.tzinfo is not None or day != day.normalize() or day not in price.index:
        raise ValueError('Actual naive completed CORN decision session required')
    history = price.loc[:day, names].astype(float)
    flags = events.loc[:day, names]
    if flags.isna().any().any():
        raise ValueError('Known boolean CORN event history required')
    if len(history) < 6:
        raise ValueError('Six actual closes required for mature CORN query')
    values = history.to_numpy(dtype=float)
    valid = np.isfinite(values) & (values > 0)
    ratios = np.full(values.shape, np.nan)
    with np.errstate(divide='ignore', invalid='ignore', over='ignore', under='ignore'):
        np.divide(values[1:], values[:-1], out=ratios[1:],
                  where=valid[1:] & valid[:-1])
    ratios[~np.isfinite(ratios) | (ratios <= 0)] = np.nan
    ratios[flags.to_numpy(dtype=bool)] = np.nan
    current = ratios[-5:]
    if not np.isfinite(current).all() or not (current > 0).all():
        raise ValueError('UNKNOWN_CORN_CURRENT_PATTERN:five complete positive ratios required')
    return pd.DataFrame(ratios, index=history.index, columns=names)
