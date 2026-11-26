"""One-hour recovery as a fraction of the three-hour selloff."""

__alpha_meta__ = {
    "id": "core_crypto_panic_bounce",
    "theme": ["reversal", "momentum"],
    "formula_latex": r"\log(C_t/C_{t-1})/L",
    "columns_required": ["close"],
    "extras_required": ["recovery"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["recovery"]
