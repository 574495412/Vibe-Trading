"""Last fully closed hourly return as a conventional reversal control."""

__alpha_meta__ = {
    "id": "core_rolling_reference_recent_1h",
    "theme": ["reversal"],
    "formula_latex": r"-\log(C_t/C_{t-1h})",
    "columns_required": ["close"],
    "extras_required": ["recent_hour_log_return"],
    "universe": ["crypto", "futures"],
    "frequency": ["1h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -panel["recent_hour_log_return"]
