"""Beta-adjusted price momentum using a caller-supplied market benchmark."""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_market_residual_momentum_126_63",
    "nickname": "市场残差动量 126／63",
    "theme": ["momentum"],
    "formula_latex": (
        r"\beta_{i,t}=\frac{\operatorname{Cov}_{126,t-1}(r_i,r_m)}"
        r"{\operatorname{Var}_{126,t-1}(r_m)},\quad "
        r"e_{i,t}=r_{i,t}-\beta_{i,t}r_{m,t},\quad "
        r"S_{i,t}=\frac{\sum_{j=0}^{62}e_{i,t-j}}{\operatorname{Std}_{63}(e_i)}"
    ),
    "columns_required": ["close"],
    "extras_required": ["benchmark_close"],
    "universe": ["equity_us", "crypto"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 190,
    "stage": "research",
    "notes": (
        "Single-market-beta adjusted momentum proxy, not the Fama-French three-factor "
        "residual momentum model. close and benchmark_close must have exactly matching "
        "daily timestamps and asset columns; each benchmark_close column identifies "
        "the benchmark for that asset. Values must be complete total-return-compatible "
        "closes, available by the signal time; callers must align same-session closes "
        "or lag later-closing benchmarks. Beta uses 126 paired daily returns ending "
        "before the residual date. Score is the 63-day sum of market-adjusted returns "
        "divided by their sample standard deviation. Missing values, incomplete windows, "
        "and zero variance remain unknown; no forward filling or zero substitution."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Compute the trailing CAPM-style market-adjusted momentum score.

    Each benchmark column is aligned one-to-one with an asset column. A common
    benchmark may be repeated across columns by the caller. A complete 126-day
    beta window and 63 subsequent daily residuals are required; a missing price
    invalidates the dependent returns and rolling windows.
    """
    close = panel["close"]
    benchmark = panel["benchmark_close"]
    if not isinstance(close, pd.DataFrame) or not isinstance(benchmark, pd.DataFrame):
        raise TypeError("close and benchmark_close must be DataFrames")
    if not close.index.equals(benchmark.index) or not close.columns.equals(benchmark.columns):
        raise ValueError("close and benchmark_close must have identical index and columns")
    if not close.index.is_unique or not close.index.is_monotonic_increasing or not close.columns.is_unique:
        raise ValueError("indices must be unique and increasing and columns must be unique")

    close = close.astype(float).where(lambda frame: np.isfinite(frame) & (frame > 0))
    benchmark = benchmark.astype(float).where(lambda frame: np.isfinite(frame) & (frame > 0))
    asset_returns = close.pct_change(fill_method=None)
    market_returns = benchmark.pct_change(fill_method=None)
    market_variance = market_returns.rolling(126, min_periods=126).var(ddof=1).shift(1)
    paired_covariance = asset_returns.rolling(126, min_periods=126).cov(market_returns).shift(1)
    beta = paired_covariance.div(market_variance.where(market_variance > 0))
    residual = (asset_returns - beta * market_returns).replace([np.inf, -np.inf], np.nan)
    residual_window = residual.rolling(63, min_periods=63)
    residual_vol = residual_window.std(ddof=1)
    score = residual_window.sum().div(residual_vol.where(residual_vol > 0))
    return score.replace([np.inf, -np.inf], np.nan)
