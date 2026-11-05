"""Research-only annual cash-flow improvement scaled by total assets."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.factors.base import zscore

__alpha_meta__ = {
    "id": "core_cfo_improvement_assets",
    "nickname": "经营现金流改善／总资产",
    "theme": ["quality"],
    "formula_latex": r"z((CFO_t-CFO_{t-1})/Assets_t)",
    "columns_required": ["fund:cfo", "fund:previous_cfo", "fund:total_assets"],
    "extras_required": ["available_at"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 0,
    "stage": "research",
    "notes": (
        "Annual current and preceding CFO and current assets must be supplied by a "
        "same-filing, same-currency as-of adapter; this function cannot verify the "
        "filing provenance. available_at must be timezone-aware and no later than the "
        "decision timestamp. Missing, conflicting or unavailable inputs remain NaN. "
        "A previously viewed 100-stock historical sample had train-only random-control "
        "evidence; a post-hoc SCCO cash sensitivity account is not the original "
        "strategy or prospective proof. This is a research factor, not production approval."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    assets = panel["fund:total_assets"]
    current = panel["fund:cfo"]
    previous = panel["fund:previous_cfo"]
    available = panel["available_at"]
    if not isinstance(assets.index, pd.DatetimeIndex) or assets.index.tz is None:
        raise ValueError("decision index must be timezone-aware")
    for frame in (current, previous, available):
        if not frame.index.equals(assets.index) or not frame.columns.equals(assets.columns):
            raise ValueError("factor inputs must have identical index and columns")
    known = pd.DataFrame(False, index=assets.index, columns=assets.columns)
    for symbol in available:
        times = available[symbol]
        if not isinstance(times.dtype, pd.DatetimeTZDtype):
            raise ValueError("available_at must contain timezone-aware datetime columns")
        known[symbol] = times.notna() & (times <= assets.index)
    assets = assets.astype(float).where(lambda x: np.isfinite(x) & x.gt(0))
    current = current.astype(float).where(lambda x: np.isfinite(x))
    previous = previous.astype(float).where(lambda x: np.isfinite(x))
    return zscore(((current - previous) / assets).where(known))
