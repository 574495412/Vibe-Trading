"""Novy-Marx intermediate momentum using completed month-end total returns."""

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_intermediate_momentum_12_7",
    "nickname": "中段动量（执行月前第 12 至第 7 个月）",
    "theme": ["momentum"],
    "formula_latex": r"P_{d-6}/P_{d-12}-1",
    "columns_required": ["close"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "min_warmup_bars": 253,
    "decay_horizon": 21,
    "stage": "research",
    "notes": "Total-return closes. d is the observation month, one month before the portfolio return month.",
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"].where(lambda frame: np.isfinite(frame) & frame.gt(0))
    months = close.index.to_period("M")
    last_session = ~months.duplicated(keep="last")
    month_ends = close.loc[last_session].set_axis(months[last_session], axis=0)
    end = month_ends.reindex(months - 6).set_axis(close.index, axis=0)
    start = month_ends.reindex(months - 12).set_axis(close.index, axis=0)
    return end.div(start).sub(1.0)
