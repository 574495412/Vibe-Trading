"""Realized price volatility on the same formation data."""

__alpha_meta__ = {
    "id": "core_crypto_impact_sample_price_volatility",
    "theme": ["volatility"],
    "formula_latex": r"operatorname{sd}(R)",
    "columns_required": ["close"],
    "extras_required": ["price_std"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["price_std"]
