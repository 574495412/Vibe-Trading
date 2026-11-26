"""Frozen actual-holdings monthly retention invariants, not profit assertions."""

import importlib.util
from pathlib import Path
import pandas as pd
import pytest

FILE = Path(__file__).resolve().parents[1] / "research/crypto_equity_capital_20261110_v5/hk_signal.py"


def engine():
    spec = importlib.util.spec_from_file_location("capital_signal", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SignalEngine()


@pytest.mark.parametrize(
    "held,expected",
    [
        (set(), {"A", "B", "C"}),
        ({"C", "D", "E"}, {"A", "C", "D"}),
        ({"C", "D", "X"}, {"A", "B", "C"}),
        ({"A", "B"}, {"A", "B", "C"}),
    ],
)
def test_actual_eligible_incumbents_keep_two_elective_limit_and_forced_exit(held, expected):
    target = engine().select_rebalance_targets(
        {"A": 1, "B": 0.9, "C": 0.8, "D": 0.7, "E": 0.6, "X": 0}, frozenset(held)
    )
    assert set(target) == expected
    assert sum(target.values()) == pytest.approx(0.8)
    assert all(w == pytest.approx(0.8 / 3) for w in target.values())
    assert len((held - {"X"}) - target.keys()) <= 1


def test_fewer_than_three_admitted_scores_does_not_hold_ineligible_names():
    assert engine().select_rebalance_targets({"A": 0.8, "B": 0.6, "C": 0}, frozenset({"C"})) == {}


def test_complete_prior_scores_and_future_perturbation_do_not_rewrite_prefix():
    dates = pd.bdate_range("2024-01-01", periods=12)
    data = {
        str(i): pd.DataFrame({"riskadj_score": [i] * 12, "core_member": 1, "active": [0] * 3 + [1] * 9}, index=dates)
        for i in range(5)
    }
    obj = engine()
    full = obj.generate(data)
    assert all(s.iloc[:3].eq(0).all() for s in full.values())
    short = obj.generate({s: f.iloc[:7] for s, f in data.items()})
    for s in data:
        pd.testing.assert_series_equal(full[s].iloc[:7], short[s])
    for f in data.values():
        f.loc[dates[7] :, "riskadj_score"] *= -100
    after = obj.generate(data)
    for s in data:
        pd.testing.assert_series_equal(after[s].iloc[:7], full[s].iloc[:7])
