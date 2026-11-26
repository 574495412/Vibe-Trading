"""Low total idiosyncratic dispersion before jump filtering."""

__alpha_meta__ = {
    "id": "core_crypto_low_total_residual",
    "theme": ["volatility"],
    "formula_latex": r"-\sigma(r_i-\hat\alpha_i-\hat\beta_i r_{BTC})",
    "columns_required": ["close"],
    "extras_required": ["residual"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -panel["residual"]
