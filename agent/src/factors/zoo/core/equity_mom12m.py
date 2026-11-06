"""Calendar-month 12-1 momentum, separate from the 252/21-session factor."""
import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_equity_mom12m", "theme": ["momentum"],
    "formula_latex": "P_{t-1}/P_{t-12}-1",
    "columns_required": ["close"], "universe": ["equity_us"],
    "frequency": ["1M"], "decay_horizon": 63,
    "min_warmup_bars": 13, "stage": "research",
    "notes": "Consecutive calendar-month adjusted prices; all13 prices required. "
    "Conservative Formula monthly component; not a claim of CRSP reproduction."
}


def compute(panel):
    close = panel["close"].astype(float)
    if not isinstance(close.index, pd.DatetimeIndex) or not close.index.is_unique or not close.index.is_monotonic_increasing:
        raise ValueError("Require chronological monthly observations")
    if len(close) > 1 and not np.all(np.diff(close.index.to_period("M").asi8) == 1):
        raise ValueError("Require consecutive months")
    close = close.where(np.isfinite(close) & (close > 0))
    valid = close.notna().rolling(13, min_periods=13).sum().eq(13)
    return (close.shift(1) / close.shift(12) - 1).where(valid)
