"""Raw loss magnitude during the three-hour washout."""

__alpha_meta__ = {
    "id": "core_crypto_panic_loss",
    "theme": ["reversal"],
    "formula_latex": r"-\log(C_{t-1}/C_{t-4})",
    "columns_required": ["close"],
    "extras_required": ["loss"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["loss"]
