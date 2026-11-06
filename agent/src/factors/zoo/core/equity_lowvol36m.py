"""Monthly total-return volatility component of the Conservative Formula."""
import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_equity_lowvol36m", "theme": ["volatility"],
    "formula_latex": "-std_0(r_{t-35},...,r_t)",
    "columns_required": ["close"], "universe": ["equity_us"],
    "frequency": ["1M"], "decay_horizon": 63,
    "min_warmup_bars": 37, "stage": "research",
    "notes": "Use consecutive monthly total-return-adjusted prices. Positive monthly "
    "returns capped at 500% per source. No gap filling. Higher score means lower risk."
}


def compute(panel):
    close = panel["close"].astype(float)
    if not isinstance(close.index, pd.DatetimeIndex) or not close.index.is_unique or not close.index.is_monotonic_increasing:
        raise ValueError("Require chronological monthly observations")
    if len(close) > 1 and not np.all(np.diff(close.index.to_period("M").asi8) == 1):
        raise ValueError("Require consecutive months")
    close = close.where(np.isfinite(close) & (close > 0))
    ret = close.pct_change(fill_method=None).clip(upper=5)
    return -ret.rolling(36, min_periods=36).std(ddof=0)
