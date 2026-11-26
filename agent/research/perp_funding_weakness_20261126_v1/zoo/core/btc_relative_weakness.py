"""Crypto price weakness against BTC as the standalone short control."""

from short_scores import weakness

__alpha_meta__ = {
    "id": "core_btc_relative_weakness",
    "theme": ["momentum"],
    "formula_latex": r"[r_{BTC}-r_i]_+",
    "columns_required": ["close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 2,
    "stage": "research",
}


def compute(panel):
    return weakness(panel)
