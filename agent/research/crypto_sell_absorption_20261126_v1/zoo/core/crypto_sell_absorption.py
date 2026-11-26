"""Standardized current price response residual under negative taker flow."""

__alpha_meta__ = {
    "id": "core_crypto_sell_absorption",
    "theme": ["microstructure", "reversal"],
    "formula_latex": r"(r_t-\hat\alpha-\hat\beta x_t)/\hat\sigma_{\epsilon}",
    "columns_required": ["close"],
    "extras_required": ["absorption"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["absorption"]
