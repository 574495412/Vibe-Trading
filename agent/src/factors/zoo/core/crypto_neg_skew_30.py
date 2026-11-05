"""Negative skewness of 30 completed crypto daily returns."""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_crypto_neg_skew_30",
    "nickname": "加密三十日负偏度",
    "theme": ["volatility", "reversal"],
    "formula_latex": r"-\operatorname{skew}(r_{t-29},\ldots,r_t)",
    "columns_required": ["close"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 31,
    "stage": "validated",
    "notes": (
        "Negative unbiased sample skewness of the previous 30 completed daily simple "
        "returns. Requires 31 consecutive finite positive closes and nonzero return "
        "variance. UTC-midnight labels must form a complete daily grid; gaps and "
        "undefined windows remain unknown. Motivated by a negative skewness association "
        "in cryptocurrency returns (https://www.sciencedirect.com/science/article/pii/"
        "S1544612320303135), but the 30-day window and perpetual universe are an "
        "adaptation. Seven-day horizon is a pre-registered secondary analysis; primary "
        "one-day random-control test did not pass the fixed test split. Historical "
        "prices and asset selection were previously examined. Factor ranking evidence "
        "does not establish positive strategy returns or production approval. The "
        "seven-day pre-registered secondary horizon passed historical random-control "
        "and Vibe factor evaluation on conditional observable labels; the factor stage "
        "describes that historical ranking result, not live execution. A later spot "
        "migration check on a small hindsight-selected 2019-2020 universe did not "
        "reproduce the association; that check is not an independent prospective test."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    if not isinstance(close, pd.DataFrame):
        raise TypeError("close must be a DataFrame")
    index = close.index
    if not isinstance(index, pd.DatetimeIndex) or index.tz is None or str(index.tz) != "UTC":
        raise ValueError("daily input must have UTC-midnight DatetimeIndex labels")
    if not index.is_unique or not index.is_monotonic_increasing or not close.columns.is_unique:
        raise ValueError("indices must be unique and increasing and columns must be unique")
    if not index.equals(index.normalize()):
        raise ValueError("daily input must have UTC-midnight DatetimeIndex labels")
    if len(index) > 1 and not (index[1:] - index[:-1] == pd.Timedelta(days=1)).all():
        raise ValueError("daily input must use a complete grid; retain gaps as NaN")
    values = close.astype(float).where(lambda x: np.isfinite(x) & (x > 0))
    returns = values.div(values.shift(1)).sub(1)
    rolling = returns.rolling(30, min_periods=30)
    return (-rolling.skew()).where(rolling.std(ddof=1).gt(0)).replace([np.inf, -np.inf], np.nan)
