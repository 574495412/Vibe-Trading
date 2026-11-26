"""Funding rate per most recently observed hour interval."""

__alpha_meta__ = {
    "id": "core_crypto_funding_cadence_level",
    "theme": ["microstructure"],
    "formula_latex": r"-f_t/\Delta t",
    "columns_required": ["close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
    "extras_required": ["funding_per_hour"],
}


def compute(panel):
    return -panel["funding_per_hour"]
