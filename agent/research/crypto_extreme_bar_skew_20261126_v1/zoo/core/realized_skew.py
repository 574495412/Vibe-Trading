"""Uncentered realized skewness control."""

__alpha_meta__ = {
    "id": "core_crypto_extreme_full_skew_control",
    "theme": ["volatility"],
    "formula_latex": r"-\sqrt{288}\,\sum r^3/(\sum r^2)^{3/2}",
    "columns_required": ["close"],
    "extras_required": ["total_skew"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -panel["total_skew"]
