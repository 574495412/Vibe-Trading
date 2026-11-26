"""Raw negative realized funding pressure."""

__alpha_meta__ = {
    "id": "core_crypto_negative_funding",
    "theme": ["reversal"],
    "formula_latex": r"-F_{24}",
    "columns_required": ["close"],
    "extras_required": ["pressure"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["pressure"]
