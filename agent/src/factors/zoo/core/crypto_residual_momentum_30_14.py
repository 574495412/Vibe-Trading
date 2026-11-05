"""Daily approximation of beta-adjusted cryptocurrency residual momentum."""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_crypto_residual_momentum_30_14",
    "nickname": "加密日频残差动量 30／14",
    "theme": ["momentum"],
    "formula_latex": (
        r"\beta_{i,t}=\frac{\operatorname{Cov}_{30,t-1}(r_i,r_m)}"
        r"{\operatorname{Var}_{30,t-1}(r_m)},\quad "
        r"e_{i,t}=r_{i,t}-\beta_{i,t}r_{m,t},\quad "
        r"S_{i,t}=\sum_{j=0}^{13}e_{i,t-j}"
    ),
    "columns_required": ["close"],
    "extras_required": ["market_return"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 45,
    "stage": "research",
    "notes": (
        "Daily-bar approximation inspired by https://github.com/FionaNi-DS/crypto-residual-momentum; "
        "not a replication of its hourly 720h beta and 336h formation windows or its long-short portfolio. "
        "Caller supplies market_return as a daily equal-weight market return DataFrame with the same "
        "index and columns as close, using a complete UTC-midnight daily grid, point-in-time "
        "constituents and returns available at the same completed candle as the asset. "
        "The market return is not a price. Beta uses 30 complete "
        "paired observations ending before the residual date; e = asset return - beta * market return "
        "does not subtract an intercept. Score sums 14 complete daily residuals without volatility "
        "scaling. Missing observations and zero market variance remain unknown; no forward filling."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return 14-day sum of daily residuals using lagged 30-day market beta.

    ``market_return`` is a same-shape daily return panel, not a price panel.
    Each column may repeat one common market return, or contain a different
    point-in-time market benchmark if defined consistently by the caller.
    """
    close = panel["close"]
    market = panel["market_return"]
    if not isinstance(close, pd.DataFrame) or not isinstance(market, pd.DataFrame):
        raise TypeError("close and market_return must be DataFrames")
    if not close.index.equals(market.index) or not close.columns.equals(market.columns):
        raise ValueError("close and market_return must have identical index and columns")
    if not close.index.is_unique or not close.index.is_monotonic_increasing or not close.columns.is_unique:
        raise ValueError("indices must be unique and increasing and columns must be unique")
    index = close.index
    if not isinstance(index, pd.DatetimeIndex) or index.tz is None or str(index.tz) != "UTC":
        raise ValueError("daily input must have UTC-midnight DatetimeIndex labels")
    if not index.equals(index.normalize()):
        raise ValueError("daily input must have UTC-midnight DatetimeIndex labels")
    if len(index) > 1 and not (index[1:] - index[:-1] == pd.Timedelta(days=1)).all():
        raise ValueError("daily input must use a complete grid; retain gaps as NaN")

    close = close.astype(float).where(lambda frame: np.isfinite(frame) & (frame > 0))
    market = market.astype(float).where(lambda frame: np.isfinite(frame) & (frame >= -1))
    returns = close.pct_change(fill_method=None)
    variance = market.rolling(30, min_periods=30).var(ddof=1).shift(1)
    covariance = returns.rolling(30, min_periods=30).cov(market).shift(1)
    beta = covariance.div(variance.where(variance > 0))
    residual = (returns - beta * market).replace([np.inf, -np.inf], np.nan)
    return residual.rolling(14, min_periods=14).sum()
