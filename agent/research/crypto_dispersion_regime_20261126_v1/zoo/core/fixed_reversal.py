"""Seven-day log-price reversal."""

__alpha_meta__ = {
    "id": "core_crypto_dispersion_reversal",
    "theme": ["momentum", "reversal"],
    "formula_latex": r"-r_{7d}",
    "columns_required": ["close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
    "extras_required": ["seven_day_return"],
}


def compute(panel):
    return -panel["seven_day_return"]
