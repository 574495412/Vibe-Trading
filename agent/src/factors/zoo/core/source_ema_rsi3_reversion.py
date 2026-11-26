"""Source EMA RSI3 diagnostic;entry gate and holding policy are separate."""

import numpy as np

__alpha_meta__ = {
    "id": "core_source_ema_rsi3_reversion",
    "theme": ["reversal"],
    "formula_latex": r"100-RSI^{EMA(1/2)}_{3,t}",
    "columns_required": ["close"],
    "extras_required": ["source_rsi3"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "min_warmup_bars": 0,
    "decay_horizon": 5,
    "stage": "research",
    "notes": "Local weekly-rotation source input,not Wilder RSI or a changed Connors strategy. "
    "Source C only filters new entries;held top10 winners remain independent of RSI.",
}


def compute(panel):
    value = panel["source_rsi3"]
    return (100.0 - value).where(np.isfinite(value) & value.ge(0) & value.le(100))
