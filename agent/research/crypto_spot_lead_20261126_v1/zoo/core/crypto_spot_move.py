"""Spot price innovation without the perpetual comparator."""

__alpha_meta__ = {
    "id": "core_crypto_spot_move",
    "theme": ["momentum"],
    "formula_latex": r"r^{spot}_t",
    "columns_required": ["close"],
    "extras_required": ["spot_return"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["spot_return"]
