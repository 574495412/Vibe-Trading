"""Mean daily price impact on the same formation data."""

__alpha_meta__ = {
    "id": "core_crypto_price_impact_mean_control",
    "theme": ["liquidity"],
    "formula_latex": r"operatorname{mean}(|R|/V_{mathrm{USDT}})",
    "columns_required": ["close"],
    "extras_required": ["impact_mean"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["impact_mean"]
