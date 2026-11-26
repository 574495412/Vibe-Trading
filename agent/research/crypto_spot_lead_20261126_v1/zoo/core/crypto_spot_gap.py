"""Unweighted spot minus perpetual price innovation."""

__alpha_meta__ = {
    "id": "core_crypto_spot_gap",
    "theme": ["microstructure"],
    "formula_latex": r"r^{spot}_t-r^{perp}_t",
    "columns_required": ["close"],
    "extras_required": ["gap"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["gap"]
