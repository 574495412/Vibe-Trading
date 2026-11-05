"""Frozen 252/21-bar momentum ranking proxy for offline research.

The output is a cross-sectional sample z-score of the adjusted price return
from 252 to 21 observed panel rows before each signal date. It is not a
replication of the published Carhart/French momentum portfolio and says
nothing about transaction costs or economic performance. Input rows must be
a common, ordered trading calendar: absent asset bars remain NaN, not filled.

Current and endpoint prices must be finite and strictly positive. This is
only a price availability rule, not proof of point-in-time universe membership
or execution eligibility; the caller must provide and apply those separately.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from research.high_quality_factors.price_types import reject_invalid_price_types


def momentum_252_21(
    adjusted_close: pd.DataFrame, *, eligible: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Return a date-by-security matrix of causal momentum z-scores.

    At row t, scores use prices at t-252 and t-21; t's price is used solely
    to determine current availability. No intervening prices are read. A
    cross-section with fewer than two eligible instruments, zero sample
    standard deviation, or a standard deviation that overflows is undefined
    and remains NaN. Higher is better.

    If supplied, ``eligible`` is an exactly aligned boolean point-in-time
    membership panel; missing values are ineligible. It applies at t without
    erasing earlier price history. Omitting it includes every price-eligible
    security, which is a mathematical diagnostic rather than a PIT universe.
    Returns preserve the input index and columns. The caller is responsible
    for corporate-action adjustment, security identity and execution timing.
    """
    if not isinstance(adjusted_close, pd.DataFrame):
        raise TypeError("adjusted_close must be a pandas DataFrame")
    if not isinstance(adjusted_close.index, pd.DatetimeIndex):
        raise ValueError("index must be a DatetimeIndex on a common trading calendar")
    if (adjusted_close.index.hasnans or not adjusted_close.index.is_unique
            or not adjusted_close.index.is_monotonic_increasing):
        raise ValueError("dates must be non-missing, unique, and increasing")
    if not adjusted_close.columns.is_unique or adjusted_close.columns.hasnans:
        raise ValueError("security identifiers must be non-missing and unique")
    if eligible is not None:
        if not isinstance(eligible, pd.DataFrame):
            raise TypeError("eligible must be a pandas DataFrame")
        if not (eligible.index.equals(adjusted_close.index)
                and eligible.columns.equals(adjusted_close.columns)):
            raise ValueError("eligible must have exactly the same dates and securities")
        if not all(pd.api.types.is_bool_dtype(dtype) for dtype in eligible.dtypes):
            raise ValueError("eligible columns must have boolean dtype")

    reject_invalid_price_types(adjusted_close, "adjusted close")
    close = adjusted_close.astype(float)
    valid = close.where(np.isfinite(close) & (close > 0))
    recent = valid.shift(21)
    old = valid.shift(252)
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        raw = recent.div(old).sub(1.0).where(valid.notna())
    raw = raw.where(np.isfinite(raw))
    if eligible is not None:
        raw = raw.where(eligible.fillna(False).astype(bool))
    with np.errstate(over="ignore", invalid="ignore"):
        mean = raw.mean(axis=1, skipna=True)
        std = raw.std(axis=1, ddof=1, skipna=True)
        # Dividing finite centred returns by an overflowed infinity would
        # silently turn an uncomputable cross-section into finite zero scores.
        valid_std = std.where(np.isfinite(std) & (std > 0))
        score = raw.sub(mean, axis=0).div(valid_std, axis=0)
    return score.where(np.isfinite(score))
