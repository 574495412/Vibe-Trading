"""Past returns in the execution month across the three prior years."""

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_same_calendar_month_momentum",
    "nickname": "同月季节性收益（三年）",
    "theme": ["momentum"],
    "formula_latex": r"\operatorname{mean}_{y=1,2,3}(P_{d+1-12y}/P_{d-12y}-1)",
    "columns_required": ["close"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 504,
    "stage": "research",
    "notes": "Total-return close on the market's month-end session. Requires at least two past same-month returns.",
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"].where(lambda frame: np.isfinite(frame) & frame.gt(0))
    months = close.index.tz_localize(None).to_period("M")
    last_session = ~months.duplicated(keep="last")
    month_ends = close.loc[last_session].set_axis(months[last_session], axis=0)
    observations = []
    for lag in (12, 24, 36):
        end = month_ends.reindex(months + 1 - lag).set_axis(close.index, axis=0)
        start = month_ends.reindex(months - lag).set_axis(close.index, axis=0)
        observations.append(end.div(start).sub(1.0))
    grouped = pd.concat(observations).groupby(level=0)
    return grouped.mean().where(grouped.count().ge(2)).reindex(close.index)
