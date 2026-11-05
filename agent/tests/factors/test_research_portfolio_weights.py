"""Account-free examples of the snapshot's target construction rules."""

import math

import pytest

from src.factors.research_portfolio_weights import (
    momentum_quality_targets,
    quality_equal_weight_targets,
    second_moment_long_short_targets,
    spot_trend_targets,
)


def test_spot_strictly_positive_and_unknown_not_cash():
    target = spot_trend_targets({"BTC": 0.01, "ETH": 0.0})
    assert target.weights == {"BTC": 0.4, "ETH": 0.0}
    assert target.cash_weight == pytest.approx(0.6)
    with pytest.raises(ValueError, match="unknown score"):
        spot_trend_targets({"BTC": None, "ETH": -0.1})


def test_quality_known_fraction_and_deterministic_ties():
    symbols = list("ABCDEFGH")
    quality = dict.fromkeys(symbols, 1.0)
    quality["H"] = None
    target = quality_equal_weight_targets(symbols, quality)
    for symbol in "ABCDE":
        assert target.weights[symbol] == pytest.approx(0.32 / 8 + 0.48 * 7 / 8 / 5)
    for symbol in "FGH":
        assert target.weights[symbol] == pytest.approx(0.32 / 8)
    assert target.cash_weight == pytest.approx(1 - 0.32 - 0.48 * 7 / 8)


def test_quality_less_than_five_retains_entire_quality_leg():
    symbols = list("ABCDEF")
    scores = {s: float(i) if i < 4 else math.nan for i, s in enumerate(symbols)}
    target = quality_equal_weight_targets(symbols, scores)
    assert all(value == pytest.approx(0.32 / 6) for value in target.weights.values())
    assert target.cash_weight == pytest.approx(0.68)


def test_momentum_quality_merges_legs_and_blocks_unknown():
    symbols = list("ABCDEFG")
    momentum = dict(zip(symbols, range(7), strict=True))
    quality = dict(zip(symbols, reversed(range(7)), strict=True))
    target = momentum_quality_targets(symbols, momentum, quality)
    assert target.weights["A"] == pytest.approx(0.08)
    assert target.weights["C"] == pytest.approx(0.16)
    assert target.weights["G"] == pytest.approx(0.08)
    assert target.cash_weight == pytest.approx(0.2)
    quality["D"] = None
    with pytest.raises(ValueError, match="unknown score"):
        momentum_quality_targets(symbols, momentum, quality)


def test_long_short_ceil_equal_sides_and_tied_ranks_are_disjoint():
    scores = {f"S{i:02}": 1.0 for i in range(11)}
    target = second_moment_long_short_targets(scores)
    assert [s for s, w in target.weights.items() if w > 0] == ["S00", "S01", "S02"]
    assert [s for s, w in target.weights.items() if w < 0] == ["S03", "S04", "S05"]
    assert sum(w for w in target.weights.values() if w > 0) == pytest.approx(0.5)
    assert sum(w for w in target.weights.values() if w < 0) == pytest.approx(-0.5)
    assert target.cash_weight is None
    scores["S05"] = math.nan
    with pytest.raises(ValueError, match="unknown score"):
        second_moment_long_short_targets(scores)


def test_rejects_invalid_inputs_and_incomplete_universe():
    with pytest.raises(ValueError):
        quality_equal_weight_targets(list("ABCDE"), dict.fromkeys("ABCD", 1.0))
    with pytest.raises(ValueError):
        quality_equal_weight_targets(list("AABCD"), dict.fromkeys("ABCD", 1.0))
    with pytest.raises(ValueError, match="invalid score"):
        spot_trend_targets({"BTC": float("inf"), "ETH": 1.0})
    with pytest.raises(ValueError):
        second_moment_long_short_targets({str(i): i for i in range(9)})
