"""Research candidate: multi-source fundamental quality composite."""
from __future__ import annotations

import pandas as pd

from src.factors.base import safe_div, zscore

__alpha_meta__ = {
    "id": "core_quality_compound",
    "nickname": "综合质量：盈利、现金流、低应计和低杠杆",
    "theme": ["quality"],
    "formula_latex": r"\frac{z(ROA)+z(GP/TA)+z(CFO/TA)-z(ACCR)-z(LEV)}{5}",
    "columns_required": [
        "fund:roa", "fund:gross_profitability", "fund:cfo", "fund:total_assets",
        "fund:accruals", "fund:leverage",
    ],
    "universe": ["equity_us", "equity_cn", "equity_hk"],
    "frequency": ["1d"],
    "decay_horizon": 252,
    "min_warmup_bars": 1,
    "stage": "research",
    "notes": (
        "Pre-registered composite of independent quality channels: accounting "
        "profitability, gross profitability, cash return on assets, inverse accruals "
        "and inverse leverage. Every component must be present from the same PIT-safe "
        "fundamental snapshot; no missing component is filled or reweighted. Equal "
        "weights are fixed before evaluation. This is a research candidate, not a "
        "claim that the five legs are independent or profitable."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return the equal-weight cross-sectional quality composite."""
    assets = panel["fund:total_assets"]
    components = [
        zscore(panel["fund:roa"]),
        zscore(panel["fund:gross_profitability"]),
        zscore(safe_div(panel["fund:cfo"], assets)),
        -zscore(panel["fund:accruals"]),
        -zscore(panel["fund:leverage"]),
    ]
    return sum(components) / len(components)
