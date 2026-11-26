"""Independent calendar/Decimal-EG checks without an account simulator."""
from math import fsum
from decimal import Decimal, localcontext
import numpy as np
import pandas as pd
import exchange_calendars as xcals


def independent_window(price, events, names, decision):
    day = pd.Timestamp(decision)
    current, previous = day.to_period('M'), day.to_period('M') - 1
    cal = xcals.get_calendar('XNYS', start=previous.start_time - pd.Timedelta(days=10),
                            end=current.end_time.normalize() + pd.Timedelta(days=10))
    schedule = cal.schedule
    prior = schedule.index[schedule.index.to_period('M') == previous][-1]
    end = schedule.index[schedule.index.to_period('M') == current][-1]
    assert day == end
    days = schedule.loc[prior:end].index
    selected = price.reindex(index=days, columns=sorted(names))
    for date in selected.index:
        for name in selected:
            assert np.isfinite(selected.at[date, name]) and selected.at[date, name] > 0
            assert date in events.index and not bool(events.at[date, name])
    return selected


def independent_reference(names, held, opens):
    names = sorted(names)
    values = []
    for name in names:
        quantity, quote = float(held.get(name, 0.)), opens.get(name)
        assert quantity >= 0 and np.isfinite(quantity)
        if quantity > 0: assert quote is not None and np.isfinite(quote) and quote > 0
        values.append(quantity * quote if quantity > 0 else 0.)
    mass = fsum(values)
    return pd.Series([v / mass for v in values] if mass > 0 else [1 / len(names)] * len(names), index=names)


def source_weights(prices, reference, eta=.05):
    names = list(prices.columns)
    with localcontext() as ctx:
        ctx.prec = 60
        x = [Decimal(str(float(prices.iloc[-1][s]))) / Decimal(str(float(prices.iloc[0][s]))) for s in names]
        b = [Decimal(str(float(reference[s]))) for s in names]
        gross = sum(a * value for a, value in zip(b, x, strict=True))
        raw = [a * (Decimal(str(eta)) * value / gross).exp() for a, value in zip(b, x, strict=True)]
        mass = sum(raw)
        return pd.Series([float(value / mass) for value in raw], index=names)
