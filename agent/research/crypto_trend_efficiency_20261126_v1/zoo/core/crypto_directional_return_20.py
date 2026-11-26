"""Simple price momentum with the same observation horizon."""

__alpha_meta__ = {
    "id": "core_crypto_directional_return_20",
    "theme": ["momentum"],
    "formula_latex": r"C_t/C_{t-20}-1",
    "columns_required": ["close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 21,
    "stage": "research",
}


def compute(panel):
    close = panel["close"]
    return close.div(close.shift(20)) - 1
