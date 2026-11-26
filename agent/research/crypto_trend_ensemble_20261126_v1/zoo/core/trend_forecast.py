"""Source-style composite forecast prepared by the supported factor combiner."""

__alpha_meta__ = {
    "id": "core_crypto_price_volume_trend_forecast",
    "theme": ["momentum", "liquidity"],
    "formula_latex": r"\frac{1}{14}\sum_j \bar\beta_{j,t}\,\mathrm{rank}(z_{j,t})",
    "columns_required": ["close"],
    "extras_required": ["forecast"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["forecast"]
