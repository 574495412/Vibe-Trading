"""Unadjusted lookback price reversal."""

__alpha_meta__ = {
    "id": "core_crypto_weekend_raw",
    "theme": ["reversal"],
    "formula_latex": r"-r_i",
    "columns_required": ["close"],
    "extras_required": ["raw_return"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -panel["raw_return"]
