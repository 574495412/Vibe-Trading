"""Short the weakest prior-day return."""

__alpha_meta__ = {
    "id": "core_crypto_resilient_short_weakness_control",
    "theme": ["reversal", "momentum"],
    "formula_latex": r"r_{t-1}",
    "columns_required": ["close"],
    "extras_required": ["prior_close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["close"] / panel["prior_close"] - 1
