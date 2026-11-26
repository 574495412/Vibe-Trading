"""Volatility-scaled reversal of the latest observed hourly price move."""

__alpha_meta__ = {
    "id": "core_crypto_hour_reversal",
    "theme": ["reversal"],
    "formula_latex": r"-r_t/\hat\sigma_r",
    "columns_required": ["close"],
    "extras_required": ["scaled_reversal"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["scaled_reversal"]
