"""Recent total-return momentum on equity trading sessions."""

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_recent_momentum_126_21",
    "nickname": "美股 6–1 总回报动量",
    "theme": ["momentum"],
    "formula_latex": r"P_{t-21}/P_{t-126}-1",
    "columns_required": ["close"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "min_warmup_bars": 127,
    "decay_horizon": 21,
    "stage": "research",
    "notes": "Total-return closes on actual sessions. Skip the latest 21 sessions.",
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"].where(lambda frame: np.isfinite(frame) & frame.gt(0))
    return close.shift(21).div(close.shift(126)).sub(1.0)
