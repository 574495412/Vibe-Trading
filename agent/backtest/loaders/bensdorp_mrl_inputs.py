"""Completed-bar inputs for pinned TuringTrader Bensdorp MRL rules.

This local adapter owns no orders, account state or return calculation. It is
distinct from the previously rejected weekly rotation C strategy. Source ADX
uses EMA alpha=2/(7+1), not Wilder smoothing. Source ATR is the mean of ten
individual TR/close ratios, not mean(TR)/current close.
"""
import numpy as np
import pandas as pd

from backtest.loaders.cboe_vix import _calendar


def bensdorp_mrl_inputs(ohlc, price, blocked):
    """Require151 consecutive valid sessions; reset on gaps/nonordinary events.

    Economic feature OHLC is scaled to inherited causal split-unit closes.
    Admission also requires a nominal close >=$5. These guards and the fixed
    universe are local research constraints, not source book specifications.
    """
    _calendar(price.index)
    if price.empty or not price.columns.is_unique or set(ohlc) != {"open", "high", "low", "close"}:
        raise ValueError("Four aligned OHLC and unique nonempty stock axes required")
    if any(not x.index.equals(price.index) or not x.columns.equals(price.columns) for x in [blocked, *ohlc.values()]):
        raise ValueError("Exactly aligned OHLC, prices and event boundaries required")
    if blocked.isna().any().any() or not all(pd.api.types.is_bool_dtype(x) for x in blocked.dtypes):
        raise ValueError("Known boolean event boundaries required")
    valid = np.isfinite(price) & price.gt(0)
    for frame in ohlc.values():
        valid &= np.isfinite(frame) & frame.gt(0)
    # Existing provider floats may differ by a final decimal conversion ULP;
    # reject material OHLC contradictions, never infer a missing bar.
    tolerance = ohlc["high"] * 1e-10
    valid &= ohlc["high"].ge(ohlc["low"])
    for key in ("open", "close"):
        valid &= ohlc[key].le(ohlc["high"] + tolerance) & ohlc[key].ge(ohlc["low"] - tolerance)
    close = price.where(valid)
    ratio = close / ohlc["close"]
    high = (ohlc["high"] * ratio).to_numpy(dtype=float)
    low = (ohlc["low"] * ratio).to_numpy(dtype=float)
    raw = close.to_numpy(dtype=float)
    shape = raw.shape
    rsi, adx, tr_fraction = [np.full(shape, np.nan) for _ in range(3)]
    support = np.zeros(shape, dtype=int)
    previous = np.full(shape[1], np.nan)
    old_high, old_low = previous.copy(), previous.copy()
    count = np.zeros(shape[1], dtype=int)
    up, down, plus, minus, strength = [np.zeros(shape[1]) for _ in range(5)]
    for i, current in enumerate(raw):
        okay = np.isfinite(current)
        restart = okay & (~np.isfinite(previous) | blocked.iloc[i].to_numpy())
        delta = np.where(okay & ~restart, current - previous, 0.)
        up = np.where(restart, 0., up + .5 * (np.maximum(delta, 0.) - up))
        down = np.where(restart, 0., down + .5 * (np.maximum(-delta, 0.) - down))
        rsi[i] = np.where(okay, 100. - 100. / (1. + up / np.maximum(1e-10, down)), np.nan)
        up_move = np.where(okay & ~restart, np.maximum(0., high[i] - old_high), 0.)
        down_move = np.where(okay & ~restart, np.maximum(0., old_low - low[i]), 0.)
        plus = np.where(restart, 0., plus + .25 * (np.where(up_move > down_move, up_move, 0.) - plus))
        minus = np.where(restart, 0., minus + .25 * (np.where(down_move > up_move, down_move, 0.) - minus))
        denominator = plus + minus
        dx = np.divide(100. * np.abs(plus - minus), denominator, out=np.full(shape[1], np.nan), where=denominator > 0)
        next_strength = strength + .25 * (dx - strength)
        # Pinned source EMA explicitly maps NaN recursion output to zero.
        strength = np.where(restart | np.isnan(next_strength), 0., next_strength)
        adx[i] = np.where(okay, strength, np.nan)
        tr = np.maximum(high[i], previous) - np.minimum(low[i], previous)
        tr_fraction[i] = np.where(okay & ~restart, tr / current, np.nan)
        count = np.where(okay, np.where(restart, 1, count + 1), 0)
        support[i] = count
        previous, old_high, old_low = [np.where(okay, v, np.nan) for v in (current, high[i], low[i])]
    frame = lambda values: pd.DataFrame(values, index=price.index, columns=price.columns)
    support = frame(support)
    known = support.ge(151) & ohlc["close"].ge(5.)
    rsi, adx = frame(rsi).where(known), frame(adx).where(known)
    atr = frame(tr_fraction).rolling(10, min_periods=10).mean().where(known)
    sma = close.rolling(150, min_periods=150).mean().where(known)
    known &= rsi.notna() & adx.notna() & atr.notna() & sma.notna()
    entry = known & close.gt(sma) & adx.gt(45.) & atr.gt(.04) & rsi.lt(30.)
    limit = (ohlc["close"] * .96).where(entry)
    stop = (limit * (1. - 2.5 * atr)).where(entry)
    target = (limit * 1.03).where(entry)
    return dict(close=close, sma150=sma, source_rsi3=rsi, source_adx7=adx,
                atr_fraction10=atr, support=support, known=known, entry=entry,
                entry_limit=limit, initial_stop=stop, profit_target=target)
