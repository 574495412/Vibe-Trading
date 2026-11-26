"""Four-hour simple price momentum control."""

__alpha_meta__ = {
    "id": "core_crypto_session_price_momentum",
    "formula_latex": r"C/O-1",
    "theme": ["momentum"],
    "columns_required": ["close", "open"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["close"] / panel["open"] - 1
