"""Interaction of liquidity with side-adjusted daily return."""

from scipy.special import expit

__alpha_meta__ = {
    "id": "core_nfi_liquidity_interaction",
    "theme": ["reversal"],
    "formula_latex": r"p(Y=1\mid Tag,Side,R,L,R\times L)",
    "columns_required": ["close"],
    "extras_required": ["interaction_logit"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return expit(panel["interaction_logit"])
