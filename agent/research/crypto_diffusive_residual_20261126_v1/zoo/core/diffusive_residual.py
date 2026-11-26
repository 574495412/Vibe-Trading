"""Low idiosyncratic variation outside the frozen daily residual jump band."""

__alpha_meta__ = {
    "id": "core_crypto_low_diffusive_residual",
    "theme": ["volatility"],
    "formula_latex": r"-\sigma(r_i-\hat{\alpha}_i-\hat{\beta}_i r_{BTC} \mid |\epsilon_i-\tilde{\epsilon}_i|\le 3\,1.4826\,MAD)",
    "columns_required": ["close"],
    "extras_required": ["diffusion"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -panel["diffusion"]
