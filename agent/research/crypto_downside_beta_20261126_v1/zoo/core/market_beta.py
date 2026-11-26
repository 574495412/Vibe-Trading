"""Reference ordinary BTC beta over exactly the same weekly observations."""

__alpha_meta__ = {
    "id": "core_perp_ordinary_beta",
    "theme": ["volatility"],
    "formula_latex": r"\beta_{BTC}",
    "columns_required": ["close"],
    "extras_required": ["ordinary_beta"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["ordinary_beta"].copy()
