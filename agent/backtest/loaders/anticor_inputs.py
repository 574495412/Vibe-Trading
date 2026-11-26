"""As-of adjacent-close ratios for the local native Anticor allocation rule."""
import numpy as np
import pandas as pd

from backtest.loaders.cboe_vix import _calendar
from src.quantlib.anticor_allocation import _window


def anticorrelation_relative_history(price, events, symbols, as_of, *, window=30):
    """Keep the full calendar and reject an unknown final two-window matrix.

    Immutable CSV loading remains owned by ``load_hrp_history``. This adapter
    does not load new data, calculate a portfolio or fill a missing price ratio.
    Missing prices invalidate both adjacent ratios; a known event invalidates
    its own ratio only. Only rows through the actual completed as-of are read.
    """
    window = _window(window)
    if (not isinstance(price, pd.DataFrame) or price.empty
            or not isinstance(events, pd.DataFrame) or not price.columns.is_unique
            or not price.index.equals(events.index) or not price.columns.equals(events.columns)):
        raise ValueError('Exact aligned Anticor price/event axes required')
    _calendar(price.index)
    if not all(pd.api.types.is_bool_dtype(dtype) for dtype in events.dtypes):
        raise ValueError('Known boolean Anticor event history required')
    if isinstance(symbols, (str, bytes)):
        raise ValueError('Distinct selected Anticor asset labels required')
    try:
        names = list(symbols)
    except TypeError:
        raise ValueError('Distinct selected Anticor asset labels required') from None
    if (not names or not all(isinstance(s, str) and s for s in names)
            or len(set(names)) != len(names) or not set(names) <= set(price.columns)):
        raise ValueError('Distinct selected Anticor asset labels required')
    names.sort()
    day = pd.Timestamp(as_of)
    if pd.isna(day) or day.tzinfo is not None or day != day.normalize() or day not in price.index:
        raise ValueError('Actual naive completed Anticor decision session required')
    history = price.loc[:day, names].astype(float)
    flags = events.loc[:day, names]
    if flags.isna().any().any():
        raise ValueError('Known boolean Anticor event history required')
    if len(history) < 2 * window + 1:
        raise ValueError('UNKNOWN_ANTICOR_SHORT_HISTORY:two windows plus prior actual close required')
    values = history.to_numpy(dtype=float)
    valid = np.isfinite(values) & (values > 0.)
    ratios = np.full(values.shape, np.nan)
    with np.errstate(divide='ignore', invalid='ignore', over='ignore', under='ignore'):
        np.divide(values[1:], values[:-1], out=ratios[1:], where=valid[1:] & valid[:-1])
    ratios[~np.isfinite(ratios) | (ratios <= 0.)] = np.nan
    ratios[flags.to_numpy(dtype=bool)] = np.nan
    if not np.isfinite(ratios[-2 * window:]).all() or not (ratios[-2 * window:] > 0.).all():
        raise ValueError('UNKNOWN_ANTICOR_CURRENT_PATTERN:complete final two-window matrix required')
    return pd.DataFrame(ratios, index=history.index, columns=names)
