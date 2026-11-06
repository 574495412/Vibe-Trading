"""Local implementation of McCullum's stated 12/6/3/1-month HQM rule.

Reference-only source: nickmccullum/algorithmic-trading-python,
e1e3c2e586188a9222d3de61849cfeef29d3d28a. No source code copied.
Consumes issuer-level complete calendar-month price returns, not future labels.
"""

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_community_hqm",
    "theme": ["momentum"],
    "formula_latex": "mean(rank_pct(R_1),rank_pct(R_3),rank_pct(R_6),rank_pct(R_12))",
    "columns_required": ["close"],
    "extras_required": ["return_1m", "return_3m", "return_6m", "return_12m", "eligible"],
    "universe": ["equity_us"],
    "frequency": ["1M"],
    "decay_horizon": 21,
    "min_warmup_bars": 0,
    "stage": "research",
    "notes": "Percentile average with average ties on the same eligible issuer universe. "
    "Local calendar-price-return adaptation of educational screener, not source IEX snapshot or profitable account.",
}


def monthly_returns(daily_returns):
    """Complete-month compounding; caller supplies the full session grid.

    Last partial month must not be used as a completed monthly observation.
    No absent or missing return is replaced by zero.
    """
    r = daily_returns.where(np.isfinite(daily_returns) & daily_returns.ge(-1))
    periods = r.index.tz_localize(None).to_period("M")
    result = {}
    for period, group in r.groupby(periods):
        result[period] = (1 + group).prod(min_count=len(group)) - 1
    monthly = pd.DataFrame(result).T
    return {n: (1 + monthly).rolling(n, min_periods=n).apply(np.prod, raw=True) - 1 for n in (1, 3, 6, 12)}


def compute(panel):
    valid = panel["eligible"].eq(1)
    for n in (1, 3, 6, 12):
        valid &= np.isfinite(panel[f"return_{n}m"])
    ranks = [panel[f"return_{n}m"].where(valid).rank(axis=1, pct=True, method="average") for n in (1, 3, 6, 12)]
    return sum(ranks) / 4
