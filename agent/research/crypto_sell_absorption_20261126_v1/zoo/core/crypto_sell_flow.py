"""Sell pressure magnitude from aggressive traded quote volume."""

__alpha_meta__ = {
    "id": "core_crypto_sell_flow",
    "theme": ["microstructure", "reversal"],
    "formula_latex": r"-x_t",
    "columns_required": ["close"],
    "extras_required": ["sell_flow"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["sell_flow"]
