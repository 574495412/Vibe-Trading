"""Two-hour-shifted placebo for the rolling-window test."""

__alpha_meta__ = {
    "id": "core_rolling_reference_placebo_22h",
    "theme": ["reversal"],
    "formula_latex": r"-\log(C_{t-21h}/C_{t-22h})",
    "columns_required": ["close"],
    "extras_required": ["placebo_hour_log_return"],
    "universe": ["crypto", "futures"],
    "frequency": ["1h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -panel["placebo_hour_log_return"]
