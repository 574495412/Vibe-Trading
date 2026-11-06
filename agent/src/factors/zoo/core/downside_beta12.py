"""Ang-Chen-Xing past downside beta, NBER w11824 eq5 / sections4.2–4.3.

The research portfolio additionally excludes the highest volatility quintile.
Contemporaneously realized risk is never supplied as an ex-ante signal.
"""

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_downside_beta12",
    "theme": ["volatility"],
    "formula_latex": "cov(r_i-r_f,MKT-RF | MKT-RF<mean(MKT-RF))/var(MKT-RF | condition)",
    "columns_required": ["close"],
    "extras_required": ["total_return", "market_excess", "risk_free"],
    "universe": ["equity_us"],
    "frequency": ["1M"],
    "decay_horizon": 21,
    "min_warmup_bars": 253,
    "stage": "research",
    "notes": "Month-end use: trailing 12 complete calendar months including current month. "
    "All session inputs required. No future risk estimates. Highest volatility quintile excluded in portfolio/analysis mask.",
}


def components(panel):
    r = panel["total_return"].astype(float)
    mkt = panel["market_excess"].astype(float)
    rf = panel["risk_free"].astype(float)
    market_reference = mkt.bfill(axis=1).iloc[:, 0]
    rf_reference = rf.bfill(axis=1).iloc[:, 0]
    if (
        mkt.sub(market_reference, axis=0).fillna(0).ne(0).any().any()
        or rf.sub(rf_reference, axis=0).fillna(0).ne(0).any().any()
    ):
        raise ValueError("market and RF must be common series across symbols")
    periods = r.index.tz_localize(None).to_period("M")
    down = pd.DataFrame(np.nan, index=r.index, columns=r.columns)
    beta, vol = down.copy(), down.copy()
    values = r.to_numpy()
    excess = values - rf.to_numpy()
    market = market_reference.to_numpy()
    for i, period in enumerate(periods):
        start_period = period - 11
        if start_period < periods[0]:
            continue
        start = int(periods.searchsorted(start_period))
        x = market[start : i + 1]
        raw = values[start : i + 1]
        y = excess[start : i + 1]
        complete = (
            np.isfinite(raw).all(axis=0)
            & (raw > -1).all(axis=0)
            & np.isfinite(y).all(axis=0)
            & np.isfinite(mkt.iloc[start : i + 1].to_numpy()).all(axis=0)
        )
        if len(x) < 2 or not np.isfinite(x).all():
            continue
        dx = x - x.mean()
        xx = dx @ dx
        if xx <= 0:
            continue
        all_beta = (dx @ (y - y.mean(axis=0))) / xx
        subset = x < x.mean()
        if subset.sum() < 2:
            continue
        xd = x[subset] - x[subset].mean()
        xxd = xd @ xd
        if xxd <= 0:
            continue
        yd = y[subset]
        bdown = (xd @ (yd - yd.mean(axis=0))) / xxd
        with np.errstate(invalid="ignore", divide="ignore"):
            volatility = np.log1p(raw).std(axis=0, ddof=1)
        down.iloc[i] = np.where(complete, bdown, np.nan)
        beta.iloc[i] = np.where(complete, all_beta, np.nan)
        vol.iloc[i] = np.where(complete, volatility, np.nan)
    return down, beta, vol


def compute(panel):
    return components(panel)[0]
