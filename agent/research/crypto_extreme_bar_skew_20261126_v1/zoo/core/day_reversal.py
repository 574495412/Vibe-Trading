"""Previous UTC day simple reversal control."""

__alpha_meta__ = {
    "id": "core_crypto_extreme_day_reversal_control",
    "theme": ["reversal"],
    "formula_latex": r"1-p_t/p_{t-1}",
    "columns_required": ["close"],
    "extras_required": ["prior_close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return 1 - panel["close"] / panel["prior_close"]
