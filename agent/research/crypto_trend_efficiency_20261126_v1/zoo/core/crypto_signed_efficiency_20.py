"""Signed price-path efficiency."""

__alpha_meta__ = {
    "id": "core_crypto_signed_efficiency_20",
    "theme": ["momentum"],
    "formula_latex": r"(C_t-C_{t-20})\,/\,\sum_{i=0}^{19}|C_{t-i}-C_{t-i-1}|",
    "columns_required": ["close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 21,
    "stage": "research",
}


def compute(panel):
    close = panel["close"]
    path = close.diff().abs().rolling(20).sum()
    return (close - close.shift(20)).div(path.where(path > 0))
