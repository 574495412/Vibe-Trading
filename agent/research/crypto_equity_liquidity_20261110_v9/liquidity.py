"""Input preparation and fixed entry-only liquidity admission, no account engine."""

import math

import numpy as np


def proxy_amount(frame):
    """HKD proxy value, not exchange-reported turnover or adjusted-price volume."""
    required = frame[["high", "low", "close", "volume"]].astype(float)
    valid = np.isfinite(required).all(axis=1) & required.gt(0).all(axis=1)
    valid &= required.high.ge(required[["low", "close"]].max(axis=1))
    valid &= required.low.le(required[["high", "close"]].min(axis=1))
    if (np.isfinite(required).all(axis=1) & required.volume.lt(0)).any():
        raise ValueError("Negative reported volume")
    return ((required.high + required.low + required.close) / 3 * required.volume).where(valid)


def liquidity_targets(scores, held, liquidity, count=3, budget=.8, admitted_count=5):
    """Only new names need top-five known turnover; preserve eligible holdings."""
    liquid = sorted((s for s, value in liquidity.items() if math.isfinite(value) and value > 0),
                    key=lambda s: (-liquidity[s], s))[:admitted_count]
    allowed = set(liquid) | set(held)
    ranked = sorted((s for s, score in scores.items() if math.isfinite(score) and score > 0 and s in allowed),
                    key=lambda s: (-scores[s], s))
    incumbents = [s for s in ranked if s in held][:count]
    protected = set(incumbents[:max(0, len(incumbents) - 1)])
    selected = protected.union([s for s in ranked if s not in protected][:count - len(protected)])
    return dict.fromkeys(selected, budget / count)
