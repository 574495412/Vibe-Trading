"""Offline target-weight illustrations from the 2026-11-04 research snapshot.

These functions accept *already available* scores for an explicit universe.
They do not check signal timing, source vintages, security eligibility, prices,
cash settlement, financing, execution, or profitability. They do not reproduce
the historical accounts or connect to a broker. A target is not an order.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real
from typing import Mapping, Sequence


@dataclass(frozen=True)
class ResearchTarget:
    """Signed weights against initial capital/notional; cash only for long-only targets."""

    weights: dict[str, float]
    cash_weight: float | None


def _universe(symbols: Sequence[str], minimum: int = 1) -> tuple[str, ...]:
    if isinstance(symbols, (str, bytes)):
        raise ValueError("universe must be a sequence of distinct symbols")
    symbols = tuple(symbols)
    if (len(symbols) < minimum or any(not isinstance(s, str) or not s for s in symbols)
            or len(set(symbols)) != len(symbols)):
        raise ValueError("universe must contain enough distinct nonempty symbols")
    return symbols


def _scores(symbols: tuple[str, ...], values: Mapping[str, object], *, missing: bool) -> dict[str, float]:
    if set(values) != set(symbols):
        raise ValueError("scores must explicitly cover the entire universe")
    result = {}
    for symbol in symbols:
        value = values[symbol]
        if value is None or (isinstance(value, Real) and math.isnan(value)):
            if missing:
                continue
            raise ValueError(f"unknown score: {symbol}")
        if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
            raise ValueError(f"invalid score: {symbol}")
        result[symbol] = float(value)
    return result


def _top(values: Mapping[str, float], count: int) -> list[str]:
    return sorted(values, key=lambda symbol: (-values[symbol], symbol))[:count]


def spot_trend_targets(scores: Mapping[str, object]) -> ResearchTarget:
    """BTC/ETH 28-day score: positive gets 40% each; other known values get zero.

    Both scores must be known. Unknown is not interpreted as a nonpositive trend.
    The caller is responsible for the prior completed daily candle and Monday
    00:05 UTC decision clock.
    """
    symbols = ("BTC", "ETH")
    known = _scores(symbols, scores, missing=False)
    weights = {s: 0.4 if known[s] > 0 else 0.0 for s in symbols}
    return ResearchTarget(weights, 1.0 - math.fsum(weights.values()))


def quality_equal_weight_targets(symbols: Sequence[str], quality: Mapping[str, object]) -> ResearchTarget:
    """32% equally across the full universe plus the known share of a 48% top-five leg.

    None/NaN is an explicitly unknown quality score; if fewer than five scores
    are known the entire quality leg remains cash. Ties use symbol ascending.
    The full-universe base presupposes all constituents are eligible; this
    function cannot establish that from scores.
    """
    universe = _universe(symbols, minimum=5)
    known = _scores(universe, quality, missing=True)
    weights = {s: 0.32 / len(universe) for s in universe}
    if len(known) >= 5:
        for s in _top(known, 5):
            weights[s] += 0.48 * len(known) / len(universe) / 5
    return ResearchTarget(weights, 1.0 - math.fsum(weights.values()))


def momentum_quality_targets(
    symbols: Sequence[str], momentum: Mapping[str, object], quality: Mapping[str, object]
) -> ResearchTarget:
    """40% per top-five leg, merging overlap; reject any unknown input.

    This uses the original full-input interpretation. The source report says
    missing quality inputs blocked the original ranking; it did not establish a
    full-account cash fallback. Ties use symbol ascending.
    """
    universe = _universe(symbols, minimum=5)
    momentum_known = _scores(universe, momentum, missing=False)
    quality_known = _scores(universe, quality, missing=False)
    weights = {s: 0.0 for s in universe}
    for s in _top(momentum_known, 5) + _top(quality_known, 5):
        weights[s] += 0.4 / 5
    return ResearchTarget(weights, 1.0 - math.fsum(weights.values()))


def second_moment_long_short_targets(scores: Mapping[str, object]) -> ResearchTarget:
    """50% long highest and 50% short lowest ceil(N/5), equal per side.

    The provided mapping is the already selected, eligible common pool; it is
    not constructed here. Require at least 10 fully known scores. Ties use
    symbol ascending, with the long side selected first and excluded from the
    short side, so that ties cannot put one asset on both sides. This explicit
    tie convention has not been verified against the original frozen accounts.
    Cash/margin cannot be inferred from signed notional weights.
    """
    universe = _universe(tuple(scores), minimum=10)
    known = _scores(universe, scores, missing=False)
    count = math.ceil(len(universe) / 5)
    longs = _top(known, count)
    shorts = sorted((s for s in universe if s not in longs), key=lambda s: (known[s], s))[:count]
    weights = {s: 0.0 for s in universe}
    for s in longs:
        weights[s] = 0.5 / count
    for s in shorts:
        weights[s] = -0.5 / count
    return ResearchTarget(weights, None)
