"""Negative 20-day cumulative price momentum."""

__alpha_meta__ = {
    "id": "core_crypto_comomentum_reversal_control",
    "theme": ["reversal"],
    "formula_latex": r"1-C_t/C_{t-20}",
    "columns_required": ["close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 21,
    "stage": "research",
}


def compute(panel):
    close = panel["close"]
    return 1 - close.div(close.shift(20))
