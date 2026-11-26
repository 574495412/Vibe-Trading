"""Maximum positive return control."""

__alpha_meta__ = {
    "id": "core_crypto_extreme_max_control",
    "theme": ["reversal"],
    "formula_latex": r"-\max(0,\max r)",
    "columns_required": ["close"],
    "extras_required": ["maximum"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -panel["maximum"]
