"""Unconditional direction control sharing the same features and clock."""

__alpha_meta__ = {
    "id": "core_crypto_forecast_direction",
    "theme": ["momentum"],
    "formula_latex": r"2P(r>0)-1",
    "columns_required": ["close"],
    "extras_required": ["plain_up"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 180,
    "stage": "research",
}


def compute(panel):
    return 2 * panel["plain_up"] - 1
