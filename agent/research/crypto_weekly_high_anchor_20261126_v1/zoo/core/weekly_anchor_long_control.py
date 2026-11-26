"""Yearly momentum on the high-anchoring analysis clock."""

__alpha_meta__ = {
    "id": "core_weekly_anchor_momentum_52w",
    "theme": ["momentum"],
    "formula_latex": r"C_t/C_{t-364}-1",
    "columns_required": ["close"],
    "extras_required": ["year_open"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["close"].div(panel["year_open"]).sub(1)
