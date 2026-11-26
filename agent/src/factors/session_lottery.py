"""Local session-based equity adaptations of existing crypto factor formulas.

Callers must supply the complete venue session calendar, retaining missing
asset observations as NaN. Weekends are not invented zero-return sessions.
These helpers do not infer a venue's holidays or certify source corporate actions.
"""

import numpy as np
import pandas as pd


def session_log_returns(close):
    if not isinstance(close, pd.DataFrame) or not isinstance(close.index, pd.DatetimeIndex):
        raise TypeError("Require a DataFrame with session-date DatetimeIndex")
    if not close.index.is_unique or not close.index.is_monotonic_increasing or not close.columns.is_unique:
        raise ValueError("Require unique sorted sessions and unique assets")
    values = close.astype(float).where(lambda x: np.isfinite(x) & x.gt(0))
    return np.log(values.div(values.shift(1))).replace([np.inf, -np.inf], np.nan)


def negative_max7(close):
    return -session_log_returns(close).rolling(7, min_periods=7).max()


def negative_salience30(close, benchmark_close):
    if not isinstance(benchmark_close, pd.DataFrame) or not close.index.equals(benchmark_close.index) or not close.columns.equals(benchmark_close.columns):
        raise ValueError("Benchmark must have identical session and asset axes")
    returns, benchmark = session_log_returns(close), session_log_returns(benchmark_close)
    result = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    for i in range(30, len(close)):
        asset, market = returns.iloc[i - 29:i + 1], benchmark.iloc[i - 29:i + 1]
        valid = asset.notna().all(axis=0) & market.notna().all(axis=0)
        if not valid.any():
            continue
        a, b = asset.loc[:, valid], market.loc[:, valid]
        salience = (a - b).abs() / (a.abs() + b.abs() + 0.1)
        weights = 0.7 ** salience.rank(axis=0, ascending=False, method="average")
        result.loc[result.index[i], a.columns] = -((weights * a).sum() / weights.sum() - a.mean())
    return result
