"""Rank the same recent winners by momentum alone."""

__alpha_meta__ = {
    "id": "core_momentum_liquidity_winner_control",
    "theme": ["momentum"],
    "formula_latex": r"MOM_{14}\mid MOM_{14}\in W",
    "columns_required": ["close"],
    "extras_required": ["winner_control"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 14,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["winner_control"].copy()
