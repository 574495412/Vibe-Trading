"""Research candidate: intermediate momentum scaled by recent risk."""
from __future__ import annotations

import pandas as pd

from src.factors.base import safe_div, ts_std, zscore

__alpha_meta__ = {
    "id": "core_risk_adjusted_momentum_252_21",
    "nickname": "风险调整 12–1 动量",
    "theme": ["momentum", "volatility"],
    "formula_latex": r"z\left(\frac{close_{t-21}/close_{t-252}-1}{\sigma_{63}(r_t)}\right)",
    "columns_required": ["close"],
    "universe": ["equity_us", "equity_cn", "equity_hk", "crypto"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 253,
    "stage": "research",
    "notes": (
        "Intermediate 12–1 price momentum divided by trailing 63-observation "
        "realized volatility. The 21-bar skip avoids the most recent reversal window; "
        "fixed risk scaling tests whether momentum survives after penalizing unstable "
        "names. No optimized lookback, winsorization or portfolio leverage is included. "
        "The score is a candidate characteristic, not a complete strategy."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return cross-sectional z-scored momentum per unit recent volatility."""
    close = panel["close"].where(panel["close"] > 0)
    momentum = safe_div(close.shift(21) - close.shift(252), close.shift(252))
    returns = close.pct_change(fill_method=None)
    volatility = ts_std(returns, 63)
    return zscore(safe_div(momentum, volatility))
