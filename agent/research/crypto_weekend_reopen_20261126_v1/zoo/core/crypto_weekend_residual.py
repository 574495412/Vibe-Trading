"""BTC-adjusted lookback reversal."""

__alpha_meta__ = {
    "id": "core_crypto_weekend_residual",
    "theme": ["reversal"],
    "formula_latex": r"-(r_i-hat{\beta}_{i,60}r_{BTC})",
    "columns_required": ["close"],
    "extras_required": ["residual"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 61,
    "stage": "research",
}


def compute(panel):
    return -panel["residual"]
