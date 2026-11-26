"""Session-clock Wilder trend strength; an independent Python implementation.

Numerical reference: TA-Lib ADX v0.8.1, unstable period zero.
https://github.com/TA-Lib/ta-lib/blob/v0.8.1/src/ta_func/ta_ADX.c
Missing observations restart the 28-observation formation segment. This is an
explicit equity-data admission policy, not TA-Lib's NaN propagation behavior.
"""

import numpy as np
import pandas as pd


def adx14(high, low, close):
    """Return unsigned ADX14 on complete venue sessions, with gaps retained."""
    for frame in [high, low, close]:
        if not isinstance(frame, pd.DataFrame) or not isinstance(frame.index, pd.DatetimeIndex):
            raise TypeError("Require session-indexed DataFrames")
        if not frame.index.is_unique or not frame.index.is_monotonic_increasing or not frame.columns.is_unique:
            raise ValueError("Require unique sorted sessions and assets")
        if not frame.index.equals(close.index) or not frame.columns.equals(close.columns):
            raise ValueError("HLC axes must match exactly")
    result = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    for symbol in close:
        highs, lows, closes = [f[symbol].to_numpy(dtype=float) for f in [high, low, close]]
        valid = np.isfinite(highs) & np.isfinite(lows) & np.isfinite(closes) & (lows > 0)
        inconsistent = valid & ((highs < lows) | (closes < lows * (1 - 1e-12)) | (closes > highs * (1 + 1e-12)))
        if inconsistent.any():
            raise ValueError(f"Inconsistent HLC for {symbol}")
        starts = np.flatnonzero(valid & ~np.r_[False, valid[:-1]])
        ends = np.flatnonzero(valid & ~np.r_[valid[1:], False]) + 1
        out = np.full(len(closes), np.nan)
        for start, end in zip(starts, ends, strict=True):
            if end - start < 28:
                continue
            hi, lo, cl = highs[start:end], lows[start:end], closes[start:end]
            up, down = np.diff(hi), -np.diff(lo)
            plus = np.where((up > 0) & (up > down), up, 0.0)
            minus = np.where((down > 0) & (down > up), down, 0.0)
            tr = np.maximum.reduce([hi[1:] - lo[1:], abs(hi[1:] - cl[:-1]), abs(lo[1:] - cl[:-1])])
            p, m, r = plus[:13].sum(), minus[:13].sum(), tr[:13].sum()
            initial_sum = 0.0
            average = None
            for j in range(13, len(tr)):
                p = p - p / 14 + plus[j]
                m = m - m / 14 + minus[j]
                r = r - r / 14 + tr[j]
                dx = None
                if r > 0:
                    positive, negative = 100 * (p / r), 100 * (m / r)
                    total = positive + negative
                    if total >= 1e-14:
                        dx = 100 * (abs(negative - positive) / total)
                if j <= 26:
                    initial_sum += dx if dx is not None else 0.0
                    if j == 26:
                        average = initial_sum / 14
                elif dx is not None:
                    average = (average * 13 + dx) / 14
                if average is not None:
                    out[start + j + 1] = average
        result[symbol] = out
    return result
