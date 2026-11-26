"""Unsigned realized variance control at the same decision times."""

__alpha_meta__ = {
    "id": "core_semivariance_total_control",
    "theme": ["volatility"],
    "formula_latex": r"-(RV^- + RV^+)",
    "columns_required": ["close"],
    "extras_required": ["up_variance", "down_variance"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -(panel["up_variance"] + panel["down_variance"])
