"""Negative maximum daily log return over seven completed crypto candles."""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_crypto_neg_max_return_7",
    "nickname": "加密七日负最大日收益",
    "theme": ["reversal", "volatility"],
    "formula_latex": r"-\max_{j=0}^{6}\log(P_{t-j}/P_{t-j-1})",
    "columns_required": ["close"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 8,
    "stage": "validated",
    "notes": (
        "Negative maximum of the seven completed UTC daily log returns, so lower "
        "maximum returns rank higher. Each score requires eight consecutive finite, "
        "positive closes on a complete UTC-midnight daily grid; missing values stay "
        "unknown and are never filled. The candle labelled t must be complete before "
        "the score is used. Inspired by Grobys and Junttila's speculation and "
        "lottery-like demand study (https://doi.org/10.1016/j.intfin.2021.101289), "
        "which used a different cryptocurrency universe and spot data. Historical "
        "perpetual-contract factor research passed fixed-split and random-control "
        "statistical tests on previously viewed history with conditional missing-data "
        "handling. The validated stage is factor-level only: the recent long-only "
        "portfolio underperformed the same-universe equal-weight price proxy and "
        "does not establish positive strategy returns, funding, trading costs, "
        "achievable execution, or production approval."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return the negative maximum log return over seven completed daily bars."""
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
    return -returns.rolling(7, min_periods=7).max()
