"""Recent traded-price momentum control."""

__alpha_meta__ = {
    "id": "core_depth_return",
    "theme": ["microstructure"],
    "formula_latex": r"r_{30m}",
    "columns_required": ["close"],
    "extras_required": ["momentum"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["momentum"]
