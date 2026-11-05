"""Negative positive-return semivariance from completed crypto daily bars."""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_crypto_neg_upsemivar_30",
    "nickname": "加密三十日负正收益半方差",
    "theme": ["volatility"],
    "formula_latex": r"-\frac{1}{30}\sum_{j=0}^{29}\max(r_{t-j},0)^2,\quad r_t=\log(P_t/P_{t-1})",
    "columns_required": ["close"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 31,
    "stage": "validated",
    "notes": (
        "Negative mean of 30 squared positive daily log returns, counting zero for "
        "nonpositive daily returns; not a mean conditional on positive returns. "
        "Requires 31 consecutive finite positive closes on a complete UTC-midnight "
        "daily grid. Missing windows remain unknown. The UTC candle must have closed "
        "before its signal is used. Inspired by crypto jump-variance research "
        "(https://www.scheller.gatech.edu/directory/research/finance/lee/pdf/"
        "crypto_variance_leewang_5feb2024.pdf); daily semi-variance includes "
        "continuous returns and is not the paper's high-frequency jump measure. "
        "Seven-day primary and one-day secondary horizons passed historical Strict "
        "random controls and FactorLibrary train/test evaluation on previously "
        "examined assets and conditionally observed labels. The validated stage "
        "describes historical cross-sectional ranking only. It is highly correlated "
        "with low total variance; recent costed spot accounts lost money and "
        "independent incremental value is not established. This is not a profitable "
        "strategy, execution or production approval; funding, identity, fills and "
        "future returns remain uncertain."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Compute the negative unconditional mean of positive squared log returns."""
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
    positive_squared = returns.pow(2).where(returns.gt(0), 0.).where(returns.notna())
    return -positive_squared.rolling(30, min_periods=30).mean()
