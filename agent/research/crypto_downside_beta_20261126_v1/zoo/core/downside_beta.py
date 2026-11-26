"""Weekly return exposure to nonpositive BTC markets."""

__alpha_meta__ = {
    "id": "core_perp_downside_beta",
    "theme": ["volatility"],
    "formula_latex": r"\beta^-_{BTC}",
    "columns_required": ["close"],
    "extras_required": ["downside_beta"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["downside_beta"].copy()
