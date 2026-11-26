"""Inverse relative short-run volatility."""

__alpha_meta__ = {
    "id": "core_crypto_relative_rms",
    "theme": ["volatility"],
    "formula_latex": r"1/(1+\sigma_{24}/\sigma_{168})",
    "columns_required": ["close"],
    "extras_required": ["volatility_ratio"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 8,
    "stage": "research",
}


def compute(panel):
    return 1 / (1 + panel["volatility_ratio"])
