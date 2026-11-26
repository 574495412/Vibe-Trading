"""Cross-sectional continuation on the same UTC weekday."""

__alpha_meta__ = {
    "id": "core_crypto_same_weekday_seasonality",
    "theme": ["momentum"],
    "formula_latex": r"\frac{1}{20}\sum_{k=1}^{20} r_{i,t-7k}",
    "columns_required": ["close"],
    "extras_required": ["weekday_mean"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["weekday_mean"]
