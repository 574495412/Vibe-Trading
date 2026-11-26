"""Four-week momentum on the high-anchoring analysis clock."""

__alpha_meta__ = {
    "id": "core_weekly_anchor_momentum_4w",
    "theme": ["momentum"],
    "formula_latex": r"C_t/C_{t-28}-1",
    "columns_required": ["close"],
    "extras_required": ["four_week_open"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["close"].div(panel["four_week_open"]).sub(1)
