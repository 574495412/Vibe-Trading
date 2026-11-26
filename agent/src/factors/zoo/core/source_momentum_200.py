"""Pinned source characteristic;native input owner supplies admitted history."""

import numpy as np

__alpha_meta__ = {
    "id": "core_source_momentum_200",
    "theme": ["momentum"],
    "formula_latex": r"\log(P_t/P_{t-200})/200",
    "columns_required": ["close"],
    "extras_required": ["source_momentum200"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "min_warmup_bars": 0,
    "decay_horizon": 5,
    "stage": "research",
    "notes": "Local pinned TuringTrader weekly-rotation characteristic. Input owner requires201contiguous "
    "split-unit prices,no crossed nonordinary boundary and nominal price>=5. Not independent alpha certification.",
}


def compute(panel):
    value = panel["source_momentum200"]
    return value.where(np.isfinite(value))
