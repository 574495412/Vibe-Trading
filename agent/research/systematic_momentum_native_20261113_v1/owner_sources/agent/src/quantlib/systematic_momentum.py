"""Pinned source momentum/buffer rules under native cash execution.

Source: DavideWasTaken/Systematic-Momentum cda4fd7, MIT. This local
implementation does not import its simulator, tax ledger or broker modules.
"""
import math

import numpy as np
import pandas as pd


def source_momentum_inputs(price, nonordinary, spy):
    if (not price.index.equals(nonordinary.index)
            or not price.columns.equals(nonordinary.columns)
            or nonordinary.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(t) for t in nonordinary.dtypes)
            or not price.index.equals(spy.index)):
        raise ValueError('Aligned price,event mask and SPY sessions required')
    known = np.isfinite(price) & price.gt(0)
    # Source needs only finite endpoints, not a filled or shortened126bar window.
    score = price.div(price.shift(126)).sub(1).where(known & known.shift(126, fill_value=False))
    crossed = nonordinary.rolling(126, min_periods=126).sum().gt(0)
    score = score.mask(crossed)
    score.iloc[:127] = np.nan  # Source i < lookback+1 returns no ranking.
    spy_valid = spy.where(np.isfinite(spy) & spy.gt(0))
    average = spy_valid.rolling(200, min_periods=200).mean()
    regime = spy_valid.gt(average).where(average.notna())
    return score, regime


def buffered_momentum_targets(scores, state, *, regime_ok):
    """Preserve funded incumbent quantities; new buys use native settled cash.

    Scores are raw prior-close126bar returns, not clipped engine weights.
    Current execution opens are used only for quantity-preserving sizing.
    """
    equity = float(state['equity'])
    if not math.isfinite(equity) or equity <= 0:
        raise ValueError('Positive native open equity required')
    positions, opens = state['positions'], state['opens']
    held_weights = {}
    for symbol, position in positions.items():
        size, price = float(position['size']), float(opens.get(symbol, float('nan')))
        if (not math.isfinite(size) or size < 0 or not math.isfinite(price) or price <= 0
                or position['direction'] != 1 or position['leverage'] != 1):
            raise ValueError('Funded unlevered whole-share holding and observed open required')
        held_weights[symbol] = size * price / equity
    finite = pd.Series({s:float(v) for s,v in scores.items() if math.isfinite(float(v))}, dtype=float)
    if len(finite) < 100:
        return held_weights  # Source skips review; never liquidate on a thin universe.
    exit_threshold, entry_threshold = finite.quantile(.75), finite.quantile(.90)
    selected = {s:w for s,w in held_weights.items() if s in finite and finite[s] >= exit_threshold}
    vacancies = max(0, 10 - len(selected))
    if not isinstance(regime_ok, (bool, np.bool_)) or not bool(regime_ok) or not vacancies:
        return selected
    available = float(state['available_cash'])
    if not math.isfinite(available):
        raise ValueError('Finite native settled cash required')
    available = max(0., available)
    budget = available / vacancies
    if budget < 50:
        return selected
    candidates = sorted((s for s in finite.index if s not in selected
                         and finite[s] >= entry_threshold), key=lambda s:(-finite[s],s))
    for symbol in candidates:
        price = float(opens.get(symbol, float('nan')))
        if not math.isfinite(price) or price <= 0:
            continue
        selected[symbol] = budget / equity
        if len(selected) >= 10:
            break
    return selected
