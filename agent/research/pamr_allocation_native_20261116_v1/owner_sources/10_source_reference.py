"""Independent source formula/window/funded-reference checks;not account math."""
from math import fsum
import numpy as np
import pandas as pd
from scipy.optimize import bisect


def independent_window(price, events, names, decision):
    selected = price.loc[:pd.Timestamp(decision), sorted(names)].tail(2)
    assert len(selected) == 2
    for day in selected.index:
        for name in selected:
            value = float(selected.at[day, name])
            assert np.isfinite(value) and value > 0 and not bool(events.at[day, name])
    return selected


def independent_reference(names, held, opens):
    names = sorted(names)
    values = []
    for name in names:
        quantity, quote = float(held.get(name, 0.)), opens.get(name)
        assert quantity >= 0 and np.isfinite(quantity)
        if quantity > 0:
            assert quote is not None and np.isfinite(quote) and quote > 0
        values.append(quantity * quote if quantity > 0 else 0.)
    mass = fsum(values)
    return pd.Series([v / mass for v in values] if mass > 0 else [1 / len(names)] * len(names), index=names)


def source_weights(prices, reference, epsilon=.5):
    names = list(prices.columns)
    relative = [float(prices.iloc[-1][s]) / float(prices.iloc[-2][s]) for s in names]
    mean = fsum(relative) / len(names)
    centered = [value - mean for value in relative]
    denominator = fsum(value * value for value in centered)
    loss = max(0., fsum(float(reference[s]) * x for s, x in zip(names, relative, strict=True)) - epsilon)
    step = min(100000., loss / denominator) if denominator else 100000.
    raw = [float(reference[s]) - step * d for s, d in zip(names, centered, strict=True)]
    top = max(raw)
    shifted = [value - top for value in raw]
    def mass(theta): return fsum(max(0., value - theta) for value in shifted) - 1.
    theta = bisect(mass, -1., 0., xtol=5e-15)
    return pd.Series([max(0., value - theta) for value in shifted], index=names)
