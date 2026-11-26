"""Recent minus earlier total-return trend across equal-length equity windows."""

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_momentum_acceleration_231_21",
    "nickname": "美股等长窗口动量加速度",
    "theme": ["momentum"],
    "formula_latex": r"\log(P_{t-21}/P_{t-126})-\log(P_{t-126}/P_{t-231})",
    "columns_required": ["close"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "min_warmup_bars": 232,
    "decay_horizon": 21,
    "stage": "research",
    "notes": "Total-return closes. Two adjacent 105-session windows, skipping the latest 21 sessions.",
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"].where(lambda frame: np.isfinite(frame) & frame.gt(0))
    log_close = np.log(close)
    midpoint = log_close.shift(126)
    return log_close.shift(21).sub(midpoint).sub(midpoint.sub(log_close.shift(231)))
