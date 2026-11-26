"""Nominal seven-day USD-pegged supply growth."""

__alpha_meta__ = {
    "id": "core_crypto_supply_momentum",
    "theme": ["growth"],
    "formula_latex": r"\log (S_{t-2}/S_{t-9})",
    "columns_required": ["close"],
    "extras_required": ["growth"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 10,
    "stage": "research",
}


def compute(panel):
    return panel["growth"]
