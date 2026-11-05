"""Research candidate: intermediate momentum and short-term reversal."""
from __future__ import annotations

import pandas as pd

from src.factors.base import safe_div, zscore

__alpha_meta__ = {
    "id": "core_momentum_reversal_252_21",
    "nickname": "12–1 动量与 1 月反转",
    "theme": ["momentum", "reversal"],
    "formula_latex": r"(z(P_{t-21}/P_{t-252}-1)-z(P_t/P_{t-21}-1))/2",
    "columns_required": ["close"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 253,
    "stage": "research",
    "notes": (
        "Equal-weight cross-sectional standardized 12–1 momentum and negative "
        "latest 21-session return. Input close must be a causally constructed "
        "total-return index with dividends and splits, not an unadjusted nominal "
        "price. Both components must be defined. Fixed formula for research; "
        "no claim of profitability or production readiness."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return equal-weight standardized momentum and reversal scores."""
    close = panel["close"].where(panel["close"] > 0)
    momentum = safe_div(close.shift(21), close.shift(252)) - 1
    reversal = -(safe_div(close, close.shift(21)) - 1)
    return (zscore(momentum) + zscore(reversal)) / 2
