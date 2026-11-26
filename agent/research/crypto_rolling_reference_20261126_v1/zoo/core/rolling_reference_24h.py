"""Price return omitted by the rolling 24-hour reference."""

__alpha_meta__ = {
    "id": "core_rolling_reference_24h",
    "theme": ["reversal"],
    "formula_latex": r"-\log(C_{t-23h}/C_{t-24h})",
    "columns_required": ["close"],
    "extras_required": ["outgoing_hour_log_return"],
    "universe": ["crypto", "futures"],
    "frequency": ["1h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -panel["outgoing_hour_log_return"]
