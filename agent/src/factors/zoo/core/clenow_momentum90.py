"""Clenow author slide-15 formula, fixed 90-close stock-method lookback.

https://cmtassociation.org/wp-content/uploads/2025/01/Clenow-Using-Momentum.pdf
Factor extraction, not the complete weekly ATR/market-filter stock strategy.
"""

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_clenow_momentum90",
    "theme": ["momentum"],
    "formula_latex": "(exp(252*b_OLS(log(P),t))-1)*R^2",
    "columns_required": ["close"],
    "extras_required": ["price_return"],
    "universe": ["equity_us"],
    "frequency": ["1D"],
    "decay_horizon": 21,
    "min_warmup_bars": 90,
    "stage": "research",
    "notes": "Author-2025 exponential annualization, fraction units. Complete 90 closes and 89 intervening price returns. Missing corporate-action returns invalidate windows.",
}


def components(panel):
    close = panel["close"].where(np.isfinite(panel["close"]) & panel["close"].gt(0))
    r = panel["price_return"]
    good = (np.isfinite(r) & r.gt(-1)).rolling(89, min_periods=89).sum().eq(89)
    logs = np.log(close).to_numpy()
    slope_out = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    r2_out = slope_out.copy()
    x = np.arange(90, dtype=float) - 44.5
    xx = x @ x
    for i in range(89, len(close)):
        y = logs[i - 89 : i + 1]
        valid = np.isfinite(y).all(axis=0) & good.iloc[i].to_numpy()
        centered = y - y.mean(axis=0)
        xy = x @ centered
        yy = np.sum(centered**2, axis=0)
        b = xy / xx
        r2 = np.divide(xy**2, xx * yy, out=np.zeros_like(xy), where=yy > 1e-25)
        annual = np.expm1(252 * b)
        slope_out.iloc[i] = np.where(valid, annual, np.nan)
        r2_out.iloc[i] = np.where(valid, np.clip(r2, 0, 1), np.nan)
    return slope_out, r2_out


def compute(panel):
    slope, fit = components(panel)
    return slope * fit
