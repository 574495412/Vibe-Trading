"""Source-defined monthly asset signals and explicit strategy-pool adaptations.

These helpers produce unshifted close-time targets. Native execution owns the
next-open shift, cash, fees, corporate actions and lot/capacity constraints.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def monthly_trend(values: pd.Series, month_ends: pd.DatetimeIndex, periods: int = 10) -> pd.Series:
    """Faber-style total-return price/MA gate; equality retains prior state."""
    prices = values.reindex(month_ends)
    mean = prices.rolling(periods, min_periods=periods).mean()
    valid = prices.gt(0) & np.isfinite(prices) & mean.gt(0) & np.isfinite(mean)
    gate = pd.Series(np.nan, index=month_ends)
    gate.loc[valid & prices.gt(mean)] = 1.0
    gate.loc[valid & prices.lt(mean)] = 0.0
    # An incomplete observation must not inherit a stale risk-on state.
    gate.loc[~valid] = 0.0
    return gate.ffill().fillna(0.0)


def asset_momentum(values: pd.DataFrame, month_ends: pd.DatetimeIndex, top_n: int = 2) -> pd.DataFrame:
    """Top-N by trailing twelve calendar-month total return, monthly equal weight."""
    if top_n < 1 or top_n > len(values.columns):
        raise ValueError('invalid top_n')
    prices = values.reindex(month_ends).sort_index(axis=1)
    momentum = prices / prices.shift(12) - 1
    valid = np.isfinite(momentum) & prices.gt(0) & prices.shift(12).gt(0)
    chosen = momentum.where(valid).rank(axis=1, ascending=False, method='first').le(top_n)
    chosen &= valid.sum(axis=1).ge(top_n).to_numpy()[:, None]
    return chosen.astype(float) / top_n


def combine_pool(sleeves: dict[str, pd.DataFrame], regime: pd.Series, mode: str) -> pd.DataFrame:
    """Fixed five-sleeve mix or predeclared equity-trend defensive switch.

    REGIME is a local adaptation, not an original author's full strategy:
    equity trend on -> incumbent, previous stock factor and reversal equally;
    equity trend off -> gold/bond trend sleeves equally. Uninvested slots cash.
    """
    names = ['INCUMBENT', 'ORIGINAL', 'REV', 'GOLD', 'BOND']
    if set(sleeves) != set(names):
        raise ValueError('all five sleeves required; do not drop failed inputs')
    out = sleeves[names[0]] * 0
    if mode == 'EQ5':
        return sum((sleeves[n] / 5 for n in names), out)
    if mode != 'REGIME':
        raise ValueError('unknown pool mode')
    if not regime.index.equals(out.index) or not regime.isin([0., 1.]).all():
        raise ValueError('regime must be an aligned binary causal gate')
    for n in names:
        weight = regime / 3 if n in names[:3] else (1 - regime) / 2
        out += sleeves[n].mul(weight, axis=0)
    return out
