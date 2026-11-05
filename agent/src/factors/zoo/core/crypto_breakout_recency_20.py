"""Research candidate: recency of a crypto asset's trailing closing high."""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_crypto_breakout_recency_20",
    "nickname": "加密资产 20 日收盘新高时距",
    "theme": ["momentum"],
    "formula_latex": r"9.5 - (t - \operatorname{argmax}_{j=t-19,\ldots,t} P_j)",
    "columns_required": ["close"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 20,
    "stage": "research",
    "notes": (
        "Robot Wealth 20-day breakout recency: 9.5 minus days since the highest "
        "close in the latest 20 completed UTC daily candles. Tied highs select "
        "the earliest occurrence, matching the source's R which.max. The score "
        "is a time-series feature, not proof of trading profits. The UTC daily "
        "grid must be complete; any missing, nonfinite or nonpositive close "
        "makes the 20-day window unknown. Source: "
        "https://robotwealth.com/quantifying-and-combining-crypto-alphas/"
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Score how recently the first maximum close appeared in 20 daily bars."""
    close = panel["close"]
    index = close.index
    if not isinstance(index, pd.DatetimeIndex) or index.tz is None or str(index.tz) != "UTC":
        raise ValueError("Spot input requires UTC midnight daily candle labels")
    if not index.equals(index.normalize()):
        raise ValueError("Spot input requires UTC midnight daily candle labels")
    if len(index) > 1 and not (index[1:] - index[:-1] == pd.Timedelta(days=1)).all():
        raise ValueError("Spot input requires a complete daily grid; retain gaps as NaN")
    close = close.where((close > 0) & np.isfinite(close))
    # np.argmax and R which.max both select the first occurrence of a tied high.
    position = close.rolling(20, min_periods=20).apply(np.argmax, raw=True)
    return position - 9.5
