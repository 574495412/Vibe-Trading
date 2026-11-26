"""Top-trader short-position study growth score."""

__alpha_meta__ = {
    "id": "core_size_gap_growth",
    "theme": ["leverage"],
    "formula_latex": r"G \Delta\log(\mathrm{OI})",
    "columns_required": ["close"],
    "extras_required": ["gap","growth"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["gap"] * panel["growth"]
