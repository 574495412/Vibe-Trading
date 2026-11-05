"""Research candidate: low realized volatility characteristic."""
from __future__ import annotations

import pandas as pd

from src.factors.base import ts_std, zscore

__alpha_meta__ = {
    "id": "core_low_volatility_63",
    "nickname": "63 日低波动",
    "theme": ["volatility"],
    "formula_latex": r"-z(\sigma_{63}(r_t))",
    "columns_required": ["close"],
    "universe": ["equity_us", "equity_cn", "equity_hk", "crypto"],
    "frequency": ["1d"],
    "decay_horizon": 63,
    "min_warmup_bars": 64,
    "stage": "research",
    "notes": (
        "Negative 63-observation standard deviation of close-to-close returns. "
        "The long leg is lower realized volatility, a risk-adjusted return hypothesis. "
        "No volatility targeting or leverage is embedded in the factor; missing bars "
        "remain missing and the next portfolio layer must handle turnover and costs."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return cross-sectional z-scored negative realized volatility."""
    close = panel["close"].where(panel["close"] > 0)
    returns = close.pct_change(fill_method=None)
    return -zscore(ts_std(returns, 63))
