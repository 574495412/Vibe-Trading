"""Causal medium-horizon momentum and trailing closing-price peak position."""
import numpy as np


def calculate(close, volume, split, nonsimple):
    if not all(close.index.equals(x.index) and close.columns.equals(x.columns) for x in [volume, split, nonsimple]):
        raise ValueError('Identical actual-session axes required')
    if close.index.has_duplicates or not close.index.is_monotonic_increasing:
        raise ValueError('Unique ascending session dates required')
    if not (np.isfinite(split) & (split >= 1) & (split == np.floor(split))).all().all():
        raise ValueError('Only known1 or integer forward split factors belong here')
    good = np.isfinite(close) & (close > 0) & np.isfinite(volume) & (volume > 0)
    price = close.where(good)
    growth = price.mul(split).div(price.shift(1))
    log_return = np.log(growth)
    medium = np.expm1(log_return.rolling(105, min_periods=105).sum().shift(21))
    long_momentum = np.expm1(log_return.rolling(231, min_periods=231).sum().shift(21))
    # Cumulative known splits use information only through each date. Any
    # pre-window factor cancels in the current-price / trailing-peak ratio.
    consistent_price = price.mul(split.cumprod())
    high_position = consistent_price.div(consistent_price.rolling(252, min_periods=252).max())
    complete = good.rolling(253, min_periods=253).sum().eq(253)
    broken = nonsimple.astype(int).rolling(252, min_periods=252).max().gt(0)
    known = complete & ~broken
    return {'S': medium.where(known), 'H': high_position.where(known),
        'M12': long_momentum.where(known), 'known': known,
        'complete_prices': complete, 'recent_nonsimple_action': broken}
