"""Causal strategy allocation from completed native shadow-account histories.

These are allocation operators, not a return simulator. Tradeable stock targets
must be formed from the underlying sleeves and executed by the native account.
ReSolve Primer exhibits2/3 motivate IV60 and6month ranking; FAA follows the
2014-11-25 Ilya Kipnis correction. Local universe/top-count differences belong
in the caller's frozen protocol. No smoothing with future observations.
"""

import numpy as np
import pandas as pd


def allocation_features(nav, asof):
    """Only observations through asof may determine the current features."""
    if not isinstance(nav.index, pd.DatetimeIndex) or not nav.index.is_unique or not nav.index.is_monotonic_increasing:
        raise ValueError("Chronological unique DatetimeIndex required")
    if not nav.columns.is_unique or len(nav.columns) < 2:
        raise ValueError("At least two unique sleeves required")
    past = nav.loc[:asof].astype(float)
    if past.empty or past.index[-1] != pd.Timestamp(asof):
        raise ValueError("Decision close is missing")
    if not np.isfinite(past.to_numpy()).all() or not past.gt(0).all().all():
        raise ValueError("Complete positive reference NAV required")
    month = past.groupby(past.index.to_period("M")).tail(1)
    if len(month) < 7:
        raise ValueError("Seven completed month ends required")
    if not np.all(np.diff(month.index.to_period("M").asi8[-7:]) == 1):
        raise ValueError("Consecutive calendar months required")
    ret = past.pct_change(fill_method=None)
    last60 = ret.iloc[-60:]
    if len(last60) != 60 or last60.isna().any().any():
        raise ValueError("60 daily returns required")
    # Posted FAA returnsData includes return on the four-month anchor date.
    window = ret.loc[month.index[-5] :]
    vol60 = last60.std(ddof=1)
    vol4 = window.std(ddof=1)
    corr = window.corr().sum(axis=1, min_count=len(nav.columns))
    return pd.DataFrame(
        {
            "mom6": month.iloc[-1] / month.iloc[-7] - 1,
            "mom4": month.iloc[-1] / month.iloc[-5] - 1,
            "vol60": vol60,
            "vol4": vol4,
            "corr4": corr,
        }
    )


def allocate_strategies(nav, decision_dates, method, top_n=2):
    """Month-end weights; unallocated residual is cash, never renormalized away."""
    if method not in {"EQ", "IV60", "MOM6", "AAA", "FAA"}:
        raise ValueError("Unknown allocation method")
    if not isinstance(top_n, int) or not 1 <= top_n <= len(nav.columns):
        raise ValueError("Invalid top_n")
    dates = pd.DatetimeIndex(decision_dates)
    if not dates.is_unique or not dates.is_monotonic_increasing:
        raise ValueError("Chronological unique decisions required")
    weights = pd.DataFrame(0.0, index=dates, columns=nav.columns)
    for day in dates:
        features = allocation_features(nav, day)
        if method == "EQ":
            weights.loc[day] = 1 / len(nav.columns)
        elif method == "IV60":
            if not np.isfinite(features.vol60).all() or (features.vol60 <= 0).any():
                raise ValueError(f"UNDEFINED_INVERSE_VOL:{day.date()}")
            inv = 1 / features.vol60
            weights.loc[day] = inv / inv.sum()
        elif method in {"MOM6", "AAA"}:
            chosen = sorted(nav.columns, key=lambda s: (-features.loc[s, "mom6"], s))[:top_n]
            if method == "MOM6":
                weights.loc[day, chosen] = 1 / top_n
            else:
                if not np.isfinite(features.loc[chosen, "vol60"]).all() or (features.loc[chosen, "vol60"] <= 0).any():
                    raise ValueError(f"UNDEFINED_SELECTED_INVERSE_VOL:{day.date()}")
                inv = 1 / features.loc[chosen, "vol60"]
                weights.loc[day, chosen] = inv / inv.sum()
        else:
            if not np.isfinite(features[["vol4", "corr4"]].to_numpy()).all() or (features.vol4 <= 0).any():
                raise ValueError(f"UNDEFINED_FAA_CORRELATION:{day.date()}")
            rank = features.mom4.rank() + 0.5 * (-features.vol4).rank() + 0.5 * (-features.corr4).rank()
            cutoff = rank.nlargest(top_n).iloc[-1]
            chosen = rank.index[(rank >= cutoff) & (features.mom4 >= 0)]
            if len(chosen):
                weights.loc[day, chosen] = min(1 / len(chosen), 1 / top_n)
    if (
        not np.isfinite(weights.to_numpy()).all()
        or (weights < 0).any().any()
        or (weights.sum(axis=1) > 1 + 1e-12).any()
    ):
        raise ValueError("Invalid long/cash allocation")
    return weights
