"""Research candidate: cash generation plus cash-balance quality."""
from __future__ import annotations

import pandas as pd

from src.factors.base import safe_div, zscore

__alpha_meta__ = {
    "id": "core_cashflow_quality",
    "nickname": "现金流质量：经营现金流与现金储备",
    "theme": ["quality", "liquidity"],
    "formula_latex": r"\frac{z(CFO/TA)+z(Cash/TA)}{2}",
    "columns_required": ["fund:cfo", "fund:cash", "fund:total_assets"],
    "universe": ["equity_us", "equity_cn", "equity_hk"],
    "frequency": ["1d"],
    "decay_horizon": 252,
    "min_warmup_bars": 1,
    "stage": "research",
    "notes": (
        "Fixed equal-weight blend of operating cash flow and cash reserves, each scaled "
        "by total assets and cross-sectionally standardized. The hypothesis is that "
        "cash generation and balance-sheet liquidity provide complementary quality "
        "information. Weights and fields are fixed before this candidate's evaluation; "
        "missing inputs remain missing and no production approval is implied."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return the equal-weight cash-flow quality score."""
    assets = panel["fund:total_assets"]
    cfo_to_assets = safe_div(panel["fund:cfo"], assets)
    cash_to_assets = safe_div(panel["fund:cash"], assets)
    return (zscore(cfo_to_assets) + zscore(cash_to_assets)) / 2
