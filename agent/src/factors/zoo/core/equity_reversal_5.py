"""Five-session equity reversal on a total-return price index."""

import numpy as np

__alpha_meta__ = {
    "id": "core_equity_reversal_5",
    "nickname": "美股五交易日反转",
    "theme": ["reversal"],
    "formula_latex": r"1-P_t/P_{t-5}",
    "columns_required": ["close"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 6,
    "stage": "research",
    "notes": "Total-return closes. Higher scores identify recent losers. Local five-session adaptation.",
}


def compute(panel):
    close = panel["close"].where(lambda frame: np.isfinite(frame) & frame.gt(0))
    return 1 - close.div(close.shift(5))
