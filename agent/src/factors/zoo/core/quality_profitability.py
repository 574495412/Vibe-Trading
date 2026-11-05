"""Research candidate: profitability quality with distinct accounting bases."""
from __future__ import annotations

import pandas as pd

from src.factors.base import safe_div, zscore

__alpha_meta__ = {
    "id": "core_quality_profitability",
    "nickname": "盈利质量：ROA、毛利率和经营利润率",
    "theme": ["quality", "value"],
    "formula_latex": r"\frac{z(ROA)+z(GP/TA)+z(OperatingIncome/Revenue)}{3}",
    "columns_required": [
        "fund:roa",
        "fund:gross_profitability",
        "fund:operating_income",
        "fund:revenue",
    ],
    "universe": ["equity_us", "equity_cn", "equity_hk"],
    "frequency": ["1d"],
    "decay_horizon": 252,
    "min_warmup_bars": 1,
    "stage": "research",
    "notes": (
        "Fixed equal-weight blend of asset profitability, gross profitability and "
        "operating margin. The three measures use different denominators or profit "
        "levels, reducing dependence on one accounting ratio while retaining a clear "
        "profitability hypothesis. Same-date PIT inputs are required; no parameter "
        "search or future filing substitution."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return equal-weight cross-sectional profitability quality."""
    operating_margin = safe_div(panel["fund:operating_income"], panel["fund:revenue"])
    return (
        zscore(panel["fund:roa"])
        + zscore(panel["fund:gross_profitability"])
        + zscore(operating_margin)
    ) / 3
