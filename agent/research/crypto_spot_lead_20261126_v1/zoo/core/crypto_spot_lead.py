"""Spot minus perpetual innovation weighted by prior spot leadership."""

__alpha_meta__ = {
    "id": "core_crypto_spot_lead",
    "theme": ["microstructure", "momentum"],
    "formula_latex": r"(r^{spot}_t-r^{perp}_t)\max(0,a_{t-1})",
    "columns_required": ["close"],
    "extras_required": ["gap", "lead_positive"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["gap"] * panel["lead_positive"]
