"""Completed daily IBS/Cutler RSI(3) states; no ranking or account simulation.

The independently implemented paper-A interpretation is frozen in the adjacent
source note. Unknown observations and nonordinary boundaries never pad history.
"""
from collections.abc import Mapping
import math

import exchange_calendars as xcals
import numpy as np
import pandas as pd


def ibs_cutler_inputs(ohlc, price, blocked):
    """Return prior-close features on the exact input XNYS/instrument axes.

    ``price`` is an already admitted causal continuous-unit close. ``ohlc``
    contains nominal open/high/low/close panels; ``blocked`` is a fully known
    boolean nonordinary-event mask. A blocked or invalid row is excluded and
    clears both the four-close window and the independent RSI state latch.

    Output ``latch`` and ``active`` use float 0/1/NaN. ``known`` requires an
    admitted current bar, finite RSI and IBS, and a resolved RSI latch. A legal
    zero-range bar contributes a close to RSI but leaves IBS/active unknown.
    """
    if (not isinstance(price, pd.DataFrame) or price.empty
            or not isinstance(price.index, pd.DatetimeIndex)
            or price.index.tz is not None or price.index.hasnans
            or not price.index.is_unique or not price.index.is_monotonic_increasing
            or not price.index.equals(price.index.normalize())
            or not price.columns.is_unique):
        raise ValueError('Unique ordered naive daily price/instrument axes required')
    if not isinstance(ohlc, Mapping) or set(ohlc) != {'open', 'high', 'low', 'close'}:
        raise ValueError('Exact open/high/low/close input mapping required')
    panels = [blocked, *ohlc.values()]
    if any(not isinstance(frame, pd.DataFrame)
           or not frame.index.equals(price.index)
           or not frame.columns.equals(price.columns) for frame in panels):
        raise ValueError('Exact IBS/Cutler input axes required')
    if (blocked.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(dtype) for dtype in blocked.dtypes)):
        raise ValueError('Known boolean nonordinary mask required')
    dates = price.index
    calendar = xcals.get_calendar('XNYS', start=dates[0] - pd.Timedelta(days=14),
                                 end=dates[-1] + pd.Timedelta(days=14))
    if not dates.equals(calendar.sessions_in_range(dates[0], dates[-1])):
        raise ValueError('Complete XNYS session grid required; no compression')

    continuous = price.to_numpy(dtype=float, na_value=np.nan)
    bars = {name: frame.to_numpy(dtype=float, na_value=np.nan)
            for name, frame in ohlc.items()}
    valid = np.isfinite(continuous) & (continuous > 0)
    for values in bars.values():
        valid &= np.isfinite(values) & (values > 0)
    high, low = bars['high'], bars['low']
    valid &= high >= low
    for name in ('open', 'close'):
        valid &= (bars[name] >= low) & (bars[name] <= high)
    valid &= ~blocked.to_numpy(dtype=bool)

    # Re-express the OHLC bar in the supplied causal price unit. The scaled
    # close is exactly `price`, avoiding an unnecessary float round trip.
    scale = np.full(price.shape, np.nan)
    np.divide(continuous, bars['close'], out=scale, where=valid)
    valid &= np.isfinite(scale) & (scale > 0)
    with np.errstate(over='ignore', invalid='ignore'):
        scaled_high, scaled_low = high * scale, low * scale
    valid &= np.isfinite(scaled_high) & np.isfinite(scaled_low)

    rsi = np.full(price.shape, np.nan)
    ibs = np.full(price.shape, np.nan)
    latch = np.full(price.shape, np.nan)
    active = np.full(price.shape, np.nan)
    known = np.zeros(price.shape, dtype=bool)
    # Same-day positive scaling cancels in IBS. Evaluate the nominal ratio to
    # preserve exact threshold ties without scaled-price cancellation error.
    nonzero_range = valid & (high > low)
    np.divide(bars['close'] - low, high - low, out=ibs, where=nonzero_range)
    for column in range(price.shape[1]):
        closes = []
        state = math.nan
        for row in range(len(price)):
            if not valid[row, column]:
                closes.clear()
                state = math.nan
                continue
            closes.append(continuous[row, column])
            if len(closes) > 4:
                closes.pop(0)
            if len(closes) < 4:
                continue
            changes = [closes[i] - closes[i - 1] for i in range(1, 4)]
            up = math.fsum(max(change, 0.) for change in changes)
            down = math.fsum(max(-change, 0.) for change in changes)
            # Cutler uses simple three-delta sums/means, not Wilder or EMA.
            # The paper explicitly assigns 100 when summed losses are zero.
            value = 100. if down == 0. else 100. * up / (up + down)
            rsi[row, column] = value
            if value < 10.:
                state = 1.
            elif value > 40.:
                state = 0.
            latch[row, column] = state
            if (math.isfinite(value) and math.isfinite(state)
                    and math.isfinite(ibs[row, column])):
                known[row, column] = True
                active[row, column] = float(state == 1. and ibs[row, column] <= .5)

    def frame(values):
        return pd.DataFrame(values, index=price.index, columns=price.columns)

    return dict(rsi=frame(rsi), ibs=frame(ibs), latch=frame(latch),
                known=frame(known), active=frame(active))
