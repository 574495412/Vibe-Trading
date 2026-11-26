"""Signed funding-settlement acceleration."""

__alpha_meta__ = {
    "id": "core_crypto_funding_cadence_shock",
    "theme": ["microstructure"],
    "formula_latex": r"-I(4h,8h\to1h)(f_t+f_{t-1})/2",
    "columns_required": ["close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
    "extras_required": ["cadence_pressure"],
}


def compute(panel):
    return -panel["cadence_pressure"]
