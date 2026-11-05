"""Negative realized second moment of thirty completed daily log returns."""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_crypto_neg_second_moment_30",
    "nickname": "加密三十日低收益二阶矩",
    "theme": ["volatility"],
    "formula_latex": r"-\frac{1}{30}\sum_{j=0}^{29}r_{t-j}^2,\quad r_t=\log(P_t/P_{t-1})",
    "columns_required": ["close"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 31,
    "stage": "validated",
    "notes": (
        "Negative mean squared daily log return, with no demeaning. This is a "
        "realized second moment, not centered sample variance. Requires 31 consecutive "
        "finite positive closes on a complete UTC-midnight daily grid. Missing windows "
        "remain unknown; the labelled UTC candle must have completed before use. "
        "Selected for formal study after repeated historical inspection of the frozen "
        "low-second-moment comparator in the positive-semivariance research; this is "
        "an established low-risk proxy, not a new independent hypothesis. Seven-day "
        "primary and one-day secondary horizons passed historical Strict random "
        "controls at the default and optional 3.5 thresholds and FactorLibrary "
        "train/test evaluation. A later 1,000-shuffle sensitivity also passed on "
        "the same previously observed history. This validated stage describes "
        "historical cross-sectional ranking only and does not correct research selection. "
        "Low positive semivariance is highly related. Prior spot costed accounts and "
        "recent perpetual conditional events lost money; independent incremental "
        "alpha, executable fills, margin, production eligibility and future returns "
        "are not established."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Use all thirty squared returns, retaining missing windows as unknown."""
    close = panel["close"]
    if not isinstance(close, pd.DataFrame):
        raise TypeError("close must be a DataFrame")
    index = close.index
    if not isinstance(index, pd.DatetimeIndex) or index.tz is None or str(index.tz) != "UTC":
        raise ValueError("daily input must have UTC-midnight DatetimeIndex labels")
    if not index.is_unique or not index.is_monotonic_increasing or not close.columns.is_unique:
        raise ValueError("indices must be unique and increasing and columns must be unique")
    if not index.equals(index.normalize()):
        raise ValueError("daily input must have UTC-midnight DatetimeIndex labels")
    if len(index) > 1 and not (index[1:] - index[:-1] == pd.Timedelta(days=1)).all():
        raise ValueError("daily input must use a complete grid; retain gaps as NaN")
    values = close.astype(float).where(lambda x: np.isfinite(x) & (x > 0))
    returns = np.log(values.div(values.shift(1))).replace([np.inf, -np.inf], np.nan)
    return -returns.pow(2).rolling(30, min_periods=30).mean()
