"""NFI tag-only campaign payoff model."""

from scipy.special import expit

__alpha_meta__ = {
    "id": "core_nfi_liquidity_tags",
    "theme": ["reversal"],
    "formula_latex": r"p(Y=1\mid Tag,Side)",
    "columns_required": ["close"],
    "extras_required": ["tags_logit"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return expit(panel["tags_logit"])
