"""Variation of daily price impact relative to its mean."""

__alpha_meta__ = {
    "id": "core_crypto_price_impact_variation",
    "theme": ["liquidity"],
    "formula_latex": r"operatorname{sd}(|R|/V_{mathrm{USDT}})/operatorname{mean}(|R|/V_{mathrm{USDT}})",
    "columns_required": ["close"],
    "extras_required": ["impact_std", "impact_mean"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    mean = panel["impact_mean"]
    return panel["impact_std"].div(mean.where(mean > 0))
