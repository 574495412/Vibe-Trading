"""A fixed asset-level coefficient for the previous completed one-hour return."""

__alpha_meta__ = {
    "id": "core_fixed_hourly_reversal_fit",
    "theme": ["reversal"],
    "formula_latex": r"widehat{eta}_{i,2024}r_{i,t-1h	o t}",
    "columns_required": ["close"],
    "extras_required": ["calibration_slope", "recent_hour_log_return"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["calibration_slope"] * panel["recent_hour_log_return"]
