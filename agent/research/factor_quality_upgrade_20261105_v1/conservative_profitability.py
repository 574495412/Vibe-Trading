"""Experimental cash-backed profitability. No registration or account mutation.

The upstream adapter must supply same-accession, same-period annual USD facts
and an aware availability timestamp. This score is a new hypothesis, not the
NEGACCR factor and not an estimate of sustainable or distributable earnings.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "research_conservative_profitability_v1",
    "formula": "min(CFO, NetIncomeLoss_attributable_to_parent) / Assets",
    "direction": "higher is better",
    "stage": "research_only",
    "orders_enabled": False,
}


def compute(panel):
    keys = ("fund:cfo", "fund:net_income", "fund:total_assets", "available_at")
    frames = [panel[key] for key in keys]
    cfo, income, assets, available = frames
    if not isinstance(assets.index, pd.DatetimeIndex) or assets.index.tz is None:
        raise ValueError("Decision times must be timezone-aware")
    if not assets.index.is_unique or not assets.columns.is_unique:
        raise ValueError("Duplicate decisions or symbols")
    if any(not f.index.equals(assets.index) or not f.columns.equals(assets.columns) for f in frames):
        raise ValueError("All fields must have exactly aligned labels")
    known = pd.DataFrame(False, index=assets.index, columns=assets.columns)
    for symbol in assets.columns:
        times = available[symbol]
        if not isinstance(times.dtype, pd.DatetimeTZDtype):
            raise ValueError("Availability times must be timezone-aware")
        known[symbol] = times.notna() & (times <= assets.index)
    valid = known & (assets > 0) & np.isfinite(cfo) & np.isfinite(income) & np.isfinite(assets)
    # np.minimum propagates missing operands: never substitute one leg for another.
    return (np.minimum(cfo, income) / assets.where(assets > 0)).where(valid)
