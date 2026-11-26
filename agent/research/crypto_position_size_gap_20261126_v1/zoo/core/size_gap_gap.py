"""Top-trader short-position study gap score."""

__alpha_meta__ = {
    "id": "core_size_gap_gap",
    "theme": ["leverage"],
    "formula_latex": r"S_{account}-S_{position}",
    "columns_required": ["close"],
    "extras_required": ["gap"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["gap"]
