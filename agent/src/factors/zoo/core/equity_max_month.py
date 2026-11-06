"""Bali, Cakici and Whitelaw (2011): signed, calendar-month MAX.

Original paper: https://doi.org/10.1016/j.jfineco.2010.08.014
The negative sign expresses the paper's low-MAX expected-return direction.
Only the completed month-end row is used by the research strategy.
"""

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_equity_max_month",
    "nickname": "Equity calendar-month low MAX",
    "theme": ["reversal", "volatility"],
    "formula_latex": r"-\max_{d\in month(t),d\leq t}r_d",
    "columns_required": ["close"],
    "extras_required": ["total_return"],
    "universe": ["equity_us"],
    "frequency": ["1D"],
    "decay_horizon": 21,
    "min_warmup_bars": 1,
    "stage": "research",
    "notes": "Source-defined maximum arithmetic daily total return in a calendar month. "
    "Complete session grid required; missing observed returns invalidate that month to date. "
    "No rolling-21 substitution, no missing-return zero fill. Source total returns are not guaranteed CRSP-equivalent.",
}


def compute(panel):
    returns = panel["total_return"].astype(float)
    if (
        not isinstance(returns.index, pd.DatetimeIndex)
        or not returns.index.is_unique
        or not returns.index.is_monotonic_increasing
    ):
        raise ValueError("sorted unique trading-session DatetimeIndex required")
    valid = np.isfinite(returns) & (returns >= -1)
    periods = returns.index.to_period("M")
    counts = valid.groupby(periods).cumsum()
    required = pd.Series(np.arange(len(returns)), index=returns.index).groupby(periods).cumcount() + 1
    result = -returns.where(valid).groupby(periods).cummax()
    return result.where(counts.eq(required, axis=0))
