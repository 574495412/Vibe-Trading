"""Nearness to a frozen 52-week cryptocurrency close anchor."""

__alpha_meta__ = {
    "id": "core_weekly_high_anchor",
    "theme": ["momentum"],
    "formula_latex": r"C_t/max(C_{t-7i}, 0leq ileq 51)",
    "columns_required": ["close"],
    "extras_required": ["trailing_high"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    high = panel["trailing_high"]
    return panel["close"].div(high.where(high > 0))
