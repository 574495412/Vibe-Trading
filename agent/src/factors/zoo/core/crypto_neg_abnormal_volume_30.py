"""Negative abnormal daily base volume versus its prior 30-day history."""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_crypto_neg_abnormal_volume_30",
    "nickname": "加密负异常成交量 30 日",
    "theme": ["volume", "reversal"],
    "formula_latex": r"-\frac{V_t-\operatorname{mean}(V_{t-30:t-1})}{\operatorname{std}_{ddof=1}(V_{t-30:t-1})}",
    "columns_required": ["volume"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 31,
    "stage": "research",
    "notes": (
        "Negative standardized abnormal base-asset volume using today's completed UTC "
        "daily volume and the preceding 30 daily observations. Base-volume units must "
        "remain consistent within each asset and be available at candle close. This is "
        "a raw-volume proxy inspired by Garfinkel et al. (2025), not their primary "
        "supply-scaled turnover disagreement measure or proof of a perpetual-futures "
        "effect. The daily grid must be complete and all 31 values finite and nonnegative; "
        "zero is a valid observed volume, but zero prior standard deviation stays unknown. "
        "Missing or invalid data are never forward-filled."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return the negative daily volume surprise against a trailing history."""
    volume = panel["volume"]
    if not isinstance(volume, pd.DataFrame):
        raise TypeError("volume must be a DataFrame")
    index = volume.index
    if not isinstance(index, pd.DatetimeIndex) or index.tz is None or str(index.tz) != "UTC":
        raise ValueError("daily input must have UTC-midnight DatetimeIndex labels")
    if not index.is_unique or not index.is_monotonic_increasing or not volume.columns.is_unique:
        raise ValueError("indices must be unique and increasing and columns must be unique")
    if not index.equals(index.normalize()):
        raise ValueError("daily input must have UTC-midnight DatetimeIndex labels")
    if len(index) > 1 and not (index[1:] - index[:-1] == pd.Timedelta(days=1)).all():
        raise ValueError("daily input must use a complete grid; retain gaps as NaN")
    volume = volume.astype(float).where(lambda value: np.isfinite(value) & (value >= 0))
    history = volume.shift(1).rolling(30, min_periods=30)
    std = history.std(ddof=1)
    return (-(volume - history.mean()).div(std.where(std > 0))).replace([np.inf, -np.inf], np.nan)
