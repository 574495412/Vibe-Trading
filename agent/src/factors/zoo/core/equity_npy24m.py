"""Source-inspired payout arithmetic on admitted same-unit share snapshots."""
import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_equity_npy24m", "theme": ["value"],
    "formula_latex": "DY_t+1-S_t/mean(S_{t-23},...,S_t)",
    "columns_required": ["fund:reported_shares", "fund:trailing_dividend_yield"],
    "universe": ["equity_us"], "frequency": ["1M"],
    "decay_horizon": 63, "min_warmup_bars": 24, "stage": "research",
    "notes": "Local SEC adaptation of Conservative Formula share-level/24month-average "
    "definition. Includes current snapshot. +1 does not alter ranks. Caller must "
    "admit availability and consistent units across24 months. Not cash-flow NPY."
}


def compute(panel):
    shares = panel["fund:reported_shares"].astype(float)
    dy = panel["fund:trailing_dividend_yield"].astype(float)
    if not isinstance(shares.index, pd.DatetimeIndex) or not shares.index.is_unique or not shares.index.is_monotonic_increasing:
        raise ValueError("Require chronological monthly observations")
    if len(shares) > 1 and not np.all(np.diff(shares.index.to_period("M").asi8) == 1):
        raise ValueError("Require consecutive months")
    shares = shares.where(np.isfinite(shares) & (shares > 0))
    dy = dy.where(np.isfinite(dy) & (dy >= 0))
    return dy + 1 - shares / shares.rolling(24, min_periods=24).mean()
