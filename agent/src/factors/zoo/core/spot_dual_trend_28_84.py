"""Research candidate: agreement of 28- and 84-day spot trends."""
from __future__ import annotations

import pandas as pd

__alpha_meta__ = {
    "id": "core_spot_dual_trend_28_84",
    "nickname": "28／84 日现货双趋势",
    "theme": ["momentum"],
    "formula_latex": r"\min(P_t/P_{t-28}-1, P_t/P_{t-84}-1)",
    "columns_required": ["close"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 28,
    "min_warmup_bars": 85,
    "stage": "research",
    "notes": (
        "Minimum of 28-day and 84-day close returns; positive only when both "
        "trends are positive. Input must be completed UTC daily candles on a "
        "complete daily grid; any missing close in the 85-day window makes the "
        "score unknown. Fixed research hypothesis, not a trading approval."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return the weaker of two trailing trends with no gap bridging."""
    close = panel["close"].where(panel["close"] > 0)
    index = close.index
    if not isinstance(index, pd.DatetimeIndex) or index.tz is None or str(index.tz) != "UTC":
        raise ValueError("Spot input requires UTC midnight daily candle labels")
    if not index.equals(index.normalize()):
        raise ValueError("Spot input requires UTC midnight daily candle labels")
    if len(index) > 1 and not (index[1:] - index[:-1] == pd.Timedelta(days=1)).all():
        raise ValueError("Spot input requires a complete daily grid; retain gaps as NaN")
    short = close / close.shift(28) - 1
    long = close / close.shift(84) - 1
    return short.where(short <= long, long).where(close.rolling(85, min_periods=85).count() == 85)
