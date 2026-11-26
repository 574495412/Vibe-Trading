"""Raw near-band imbalance control."""

__alpha_meta__ = {
    "id": "core_depth_near",
    "theme": ["microstructure"],
    "formula_latex": r"I_{1}",
    "columns_required": ["close"],
    "extras_required": ["near"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["near"]
