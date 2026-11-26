"""Top-trader short-position study position score."""

__alpha_meta__ = {
    "id": "core_size_gap_position",
    "theme": ["leverage"],
    "formula_latex": r"-S_{position}",
    "columns_required": ["close"],
    "extras_required": ["short_position"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["short_position"]
