"""Favor the highest price impact among recent momentum losers."""

__alpha_meta__ = {
    "id": "core_momentum_liquidity_illiquid_loser",
    "theme": ["liquidity", "momentum"],
    "formula_latex": r"ILLIQ_{14}\mid MOM_{14}\in L",
    "columns_required": ["close"],
    "extras_required": ["illiquid_loser"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 14,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["illiquid_loser"].copy()
