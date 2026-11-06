"""Monthly EPS-snapshot SUE arithmetic; local QC-method research adaptation."""

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_sue_monthly", "theme": ["growth"],
    "formula_latex": "(EPS_t-EPS_{t-12})/std_0(EPS_{t-3j}-EPS_{t-12-3j},j=0..7)",
    "columns_required": ["fund:basic_eps_snapshot"],
    "universe": ["equity_us"], "frequency": ["1M"],
    "decay_horizon": 21, "min_warmup_bars": 36, "stage": "research",
    "notes": "QC SUE monthly-snapshot arithmetic, ddof=0, current innovation included. "
    "Input must have one row per consecutive calendar month. All36 EPS snapshots "
    "must be finite. SEC availability, quarter identity and split-basis admission "
    "are the caller's contract. Not analyst surprise or drift-adjusted SUE."
}


def compute(panel):
    eps = panel["fund:basic_eps_snapshot"].astype(float)
    if not isinstance(eps.index, pd.DatetimeIndex) or not eps.index.is_unique or not eps.index.is_monotonic_increasing:
        raise ValueError("SUE requires unique chronological monthly observations")
    periods = eps.index.to_period("M").asi8
    if len(periods) > 1 and not np.all(np.diff(periods) == 1):
        raise ValueError("SUE requires one observation in every consecutive month")
    eps = eps.where(np.isfinite(eps))
    changes = np.stack([(eps.shift(3 * j) - eps.shift(12 + 3 * j)).to_numpy() for j in range(8)])
    std = np.std(changes, axis=0, ddof=0)
    valid = eps.notna().rolling(36, min_periods=36).sum().eq(36)
    denom = pd.DataFrame(std, index=eps.index, columns=eps.columns)
    return ((eps - eps.shift(12)) / denom.where(denom > 0)).where(valid)
