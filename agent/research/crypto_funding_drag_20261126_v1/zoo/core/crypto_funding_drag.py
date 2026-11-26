"""Negative settled funding discounted by relative short-run volatility."""

__alpha_meta__ = {
    "id": "core_crypto_funding_drag",
    "theme": ["reversal", "volatility"],
    "formula_latex": r"-F_{24}/\max(1,\sigma_{24}/\sigma_{168})",
    "columns_required": ["close"],
    "extras_required": ["pressure", "volatility_ratio"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 8,
    "stage": "research",
}


def compute(panel):
    return panel["pressure"] / panel["volatility_ratio"].clip(lower=1)
