"""Direct signed return forecast sharing the same features and clock."""

__alpha_meta__ = {
    "id": "core_crypto_forecast_mean",
    "theme": ["momentum"],
    "formula_latex": r"\hat\beta X + \hat\alpha",
    "columns_required": ["close"],
    "extras_required": ["mean"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 180,
    "stage": "research",
}


def compute(panel):
    return panel["mean"].copy()
