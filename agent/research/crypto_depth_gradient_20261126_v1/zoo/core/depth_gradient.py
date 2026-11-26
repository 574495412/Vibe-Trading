"""Relative imbalance between near and far cumulative order-book bands."""

__alpha_meta__ = {
    "id": "core_depth_gradient",
    "theme": ["microstructure"],
    "formula_latex": r"I_{1}-I_{5}",
    "columns_required": ["close"],
    "extras_required": ["near","deep"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["near"] - panel["deep"]
