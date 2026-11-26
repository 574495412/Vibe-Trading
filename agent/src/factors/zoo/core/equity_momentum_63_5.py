"""Intermediate equity trend with a one-week skip."""

import numpy as np

__alpha_meta__ = {
    "id": "core_equity_momentum_63_5",
    "nickname": "美股三个月趋势跳过一周",
    "theme": ["momentum"],
    "formula_latex": r"P_{t-5}/P_{t-63}-1",
    "columns_required": ["close"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "decay_horizon": 10,
    "min_warmup_bars": 64,
    "stage": "research",
    "notes": "Total-return closes on actual equity sessions. Local fixed-window research hypothesis.",
}


def compute(panel):
    close = panel["close"].where(lambda frame: np.isfinite(frame) & frame.gt(0))
    return close.shift(5).div(close.shift(63)).sub(1)
