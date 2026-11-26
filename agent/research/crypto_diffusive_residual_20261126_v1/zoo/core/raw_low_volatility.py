"""Unadjusted low-volatility comparison at the same formation horizon."""

__alpha_meta__ = {
    "id": "core_crypto_low_raw_60d_volatility",
    "theme": ["volatility"],
    "formula_latex": r"-\sigma(r_i)",
    "columns_required": ["close"],
    "extras_required": ["raw"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -panel["raw"]
