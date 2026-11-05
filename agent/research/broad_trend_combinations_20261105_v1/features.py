"""Causal, explicit price-only trend characteristics for frozen broad research."""
import numpy as np
import pandas as pd


def calculate(close, volume, split, nonsimple):
    if not all(close.index.equals(x.index) and close.columns.equals(x.columns) for x in [volume, split, nonsimple]):
        raise ValueError('Identical actual-session axes required')
    if close.index.has_duplicates or not close.index.is_monotonic_increasing:
        raise ValueError('Unique ascending session dates required')
    good = np.isfinite(close) & (close > 0) & np.isfinite(volume) & (volume > 0)
    valid_split = np.isfinite(split) & (split >= 1) & (split == np.floor(split))
    if not valid_split.all().all():
        raise ValueError('Only known1 or integer forward split factors belong here')
    p = close.where(good)
    growth = p.mul(split).div(p.shift(1))
    log_return = np.log(growth)
    momentum = np.expm1(log_return.rolling(231, min_periods=231).sum().shift(21))
    sigma = growth.sub(1).rolling(63, min_periods=63).std(ddof=1)
    complete = good.rolling(253, min_periods=253).sum().eq(253)
    discontinuity = nonsimple.astype(int).rolling(252, min_periods=252).max().gt(0)
    known = complete & ~discontinuity & sigma.gt(0)
    return {'M': momentum.where(known), 'V': (-sigma).where(known),
        'R': momentum.div(sigma).where(known), 'known': known,
        'complete_prices': complete, 'recent_nonsimple_action': discontinuity}
