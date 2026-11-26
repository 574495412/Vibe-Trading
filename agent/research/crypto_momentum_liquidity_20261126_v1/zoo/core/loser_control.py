"""Rank the same recent losers by reversal alone."""

__alpha_meta__ = {
    "id": "core_momentum_liquidity_loser_control",
    "theme": ["momentum"],
    "formula_latex": r"-MOM_{14}\mid MOM_{14}\in L",
    "columns_required": ["close"],
    "extras_required": ["loser_control"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 14,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["loser_control"].copy()
