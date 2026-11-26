"""Favor the lowest price impact among recent momentum winners."""

__alpha_meta__ = {
    "id": "core_momentum_liquidity_liquid_winner",
    "theme": ["liquidity", "momentum"],
    "formula_latex": r"-ILLIQ_{14}\mid MOM_{14}\in W",
    "columns_required": ["close"],
    "extras_required": ["liquid_winner"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 14,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["liquid_winner"].copy()
