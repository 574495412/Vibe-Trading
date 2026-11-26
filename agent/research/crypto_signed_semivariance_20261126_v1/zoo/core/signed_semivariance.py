"""Paper-direction normalized signed semivariance for Binance futures."""

__alpha_meta__ = {
    "id": "core_signed_semivariance",
    "theme": ["volatility"],
    "formula_latex": r"(RV^- - RV^+) / (RV^- + RV^+)",
    "columns_required": ["close"],
    "extras_required": ["up_variance", "down_variance"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    up, down = panel["up_variance"], panel["down_variance"]
    total = up + down
    return (down - up).div(total.where(total > 0))
