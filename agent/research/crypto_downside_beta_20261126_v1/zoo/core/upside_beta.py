"""Weekly return exposure to positive BTC markets."""

__alpha_meta__ = {
    "id": "core_perp_upside_beta",
    "theme": ["volatility"],
    "formula_latex": r"\beta^+_{BTC}",
    "columns_required": ["close"],
    "extras_required": ["upside_beta"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["upside_beta"].copy()
