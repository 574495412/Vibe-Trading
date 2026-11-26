"""Completed one-day price reversal control."""

__alpha_meta__ = {
    "id": "core_crypto_funding_cadence_price",
    "theme": ["reversal"],
    "formula_latex": r"1-C_t/C_{t-24h}",
    "columns_required": ["close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
    "extras_required": ["prior_close"],
}


def compute(panel):
    return 1 - panel["close"] / panel["prior_close"]
