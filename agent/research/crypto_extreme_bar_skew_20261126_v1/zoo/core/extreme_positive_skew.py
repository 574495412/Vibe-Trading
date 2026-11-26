"""Negative skewness contribution of the strongest positive bar."""

__alpha_meta__ = {
    "id": "core_crypto_extreme_positive_skew",
    "theme": ["volatility", "reversal"],
    "formula_latex": r"-\sqrt{288}\,\max(0,\max r)^3/(\sum r^2)^{3/2}",
    "columns_required": ["close"],
    "extras_required": ["largest_skew"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -panel["largest_skew"]
