"""Negative 30-day BTC-relative crypto idiosyncratic volatility."""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_crypto_neg_idio_vol_30",
    "nickname": "加密资产 30 日负 BTC 残差波动",
    "theme": ["volatility"],
    "formula_latex": r"-\operatorname{sd}_{j=t-29}^{t}(\epsilon_{i,j}),\quad r_{i,j}=\alpha_i+\beta_i r_{\mathrm{BTC},j}+\epsilon_{i,j}",
    "columns_required": ["close"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 31,
    "stage": "research",
    "notes": (
        "The close panel must contain BTCUSDT as the explicitly chosen BTC benchmark; "
        "the benchmark uses the same price source and completed UTC daily candle clock "
        "as the assets. BTCUSDT itself is excluded, not scored. Thirty daily log "
        "returns from 31 consecutive finite positive closes are regressed on an "
        "intercept and 30 paired BTC daily log returns; the negative sample standard "
        "deviation of residuals ranks lower residual volatility higher. A complete "
        "UTC-midnight calendar is required, BTC return variance must be positive, "
        "and missing data remain unknown. This low-volatility direction was chosen "
        "after observing the opposite sign in historical tests and is not independent "
        "prospective validation. It is strongly correlated with total volatility; "
        "an OKX 2025-2026 historical costed strategy proxy lost money. Historical "
        "selection, venue, identity, fills, costs and lifecycle remain uncertain. "
        "Research only; no production or trading eligibility is established."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return negative sample residual volatility from a 30-day BTC OLS.

    The ``BTCUSDT`` column must represent the intended same-venue BTC price
    benchmark; this function cannot verify the vendor or candle completion.
    """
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
    if "BTCUSDT" not in close.columns:
        raise ValueError("close must contain BTCUSDT as the explicit BTC benchmark")

    values = close.astype(float).where(lambda x: np.isfinite(x) & (x > 0))
    returns = np.log(values.div(values.shift(1))).replace([np.inf, -np.inf], np.nan)
    market = returns["BTCUSDT"]
    market_var = market.rolling(30, min_periods=30).var(ddof=1)
    covariance = returns.rolling(30, min_periods=30).cov(market, ddof=1)
    total_var = returns.rolling(30, min_periods=30).var(ddof=1)
    residual_var = total_var - covariance.pow(2).div(market_var.where(market_var.gt(0)), axis=0)
    # Mirror the frozen research calculation: larger negative variances are unknown.
    residual_var = residual_var.where(residual_var.ge(-1e-12)).clip(lower=0)
    result = -np.sqrt(residual_var)
    result["BTCUSDT"] = np.nan
    return result
