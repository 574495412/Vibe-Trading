"""The full-window momentum control used by Long et al."""

__alpha_meta__ = {
    "id": "core_crypto_weekday_window_momentum",
    "theme": ["momentum"],
    "formula_latex": r"\frac{1}{139}\sum_{j=2}^{140} r_{i,t-j}",
    "columns_required": ["close"],
    "extras_required": ["window_mean"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["window_mean"]
