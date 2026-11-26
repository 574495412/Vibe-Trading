"""Rank allocation is scale-invariant, bounded, and does not select new names."""

import importlib.util
from pathlib import Path
import math
import pytest

FILE = Path(__file__).resolve().parents[1] / "research/crypto_equity_campaign_20261110_v6/allocation.py"
spec = importlib.util.spec_from_file_location("rank_allocation", FILE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
weights = module.capped_rank_weights


@pytest.mark.parametrize("count,budget", [(10, 1.0), (3, 0.8)])
def test_budget_cap_positive_and_unchanged_under_native_common_signal_normalization(count, budget):
    scores = {str(i): i + 1.0 for i in range(count)}
    result = weights(scores, scores, budget, count)
    scaled = weights({s: v / 10000 for s, v in scores.items()}, scores, budget, count)
    assert math.fsum(result.values()) == pytest.approx(budget)
    assert max(result.values()) <= 2 * budget / count + 1e-15
    assert min(result.values()) > 0
    assert set(result) == set(scores)
    for s in scores:
        assert result[s] == pytest.approx(scaled[s], abs=1e-15)


def test_extreme_conviction_saturates_cap_without_spending_more_budget():
    scores = {"A": 1e10, "B": 1, "C": 1}
    result = weights(scores, scores, 0.8, 3)
    assert result == pytest.approx({"A": 0.8 * 2 / 3, "B": 0.8 / 6, "C": 0.8 / 6})
    assert weights({"A": 1, "B": 1, "C": 1}, scores, 0.8, 3) == pytest.approx(dict.fromkeys(scores, 0.8 / 3))


@pytest.mark.parametrize(
    "scores,count,budget",
    [
        ({"A": 0, "B": 1}, 2, 1),
        ({"A": float("nan"), "B": 1}, 2, 1),
        ({"A": 1, "B": 1}, 3, 1),
        ({"A": 1, "B": 1}, 2, 1.1),
    ],
)
def test_missing_invalid_or_incomplete_strength_is_not_silently_equal_weighted(scores, count, budget):
    with pytest.raises(ValueError):
        weights(scores, scores, budget, count)
