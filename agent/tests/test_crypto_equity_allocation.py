"""Allocation policy invariants and monthly causal clock, separate from economics."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

FILE = Path(__file__).resolve().parents[1] / "research/crypto_equity_allocation_20261110_v2/signal_engine.py"


def load():
    spec = importlib.util.spec_from_file_location("allocation_test_signal", FILE)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def inputs(market="US"):
    dates = pd.bdate_range("2020-01-01", "2021-12-31")
    monthly = dates.to_period("M").to_series(index=dates).ne(dates.to_period("M").to_series(index=dates).shift(-1))
    count = 2 if market == "US" else 10
    frames = {}
    for i in range(count):
        frames[str(i)] = pd.DataFrame({"month_end": monthly, "active": dates >= "2020-12-31", "core_member": 1,
            "riskadj_score": count - i, "relative_strength": 0.06 if i == 0 else -0.01,
            "allocation_weight": 1 / count}, index=dates)
    return frames


@pytest.mark.parametrize("market,budget", [("US", 1), ("HK", 0.8)])
@pytest.mark.parametrize("policy", ["core", "strength", "slots"])
def test_budgets_prefix_causality_and_only_completed_month_end_changes(market, budget, policy):
    obj = load()
    obj.MARKET, obj.POLICY = market, policy
    data = inputs(market)
    full = obj.SignalEngine().generate_target_panel(data)
    assert full.loc[:"2020-12-30"].eq(0).all().all()
    assert np.allclose(full.loc["2020-12-31":].sum(axis=1), budget)
    cut = data[next(iter(data))].index.get_loc("2021-08-17") + 1
    shorter = {s: f.iloc[:cut] for s, f in data.items()}
    pd.testing.assert_frame_equal(obj.SignalEngine().generate_target_panel(shorter), full.iloc[:cut])
    for frame in data.values():
        frame.loc["2021-08-18":, ["riskadj_score", "relative_strength"]] *= -100
    pd.testing.assert_frame_equal(obj.SignalEngine().generate_target_panel(data).iloc[:cut], full.iloc[:cut])


def test_relative_allocation_applies_source_multipliers_then_keeps_budget():
    obj = load()
    obj.POLICY = "strength"
    targets = obj.SignalEngine().generate_target_panel(inputs())
    row = targets.loc["2020-12-31"]
    assert row["0"] == pytest.approx(1.75 / 2.4)
    assert row["1"] == pytest.approx(0.65 / 2.4)
    assert row.sum() == pytest.approx(1)


def test_fewer_slots_has_declared_concentration_not_unfundable_stock_filter():
    obj = load()
    obj.MARKET, obj.POLICY = "HK", "slots"
    targets = obj.SignalEngine().generate_target_panel(inputs("HK"))
    row = targets.loc["2020-12-31"]
    assert row.gt(0).sum() == 2
    assert row.loc[["0", "1"]].tolist() == [0.4, 0.4]


def test_missing_active_allocation_input_fails_instead_of_neutral_fallback():
    obj = load()
    obj.POLICY = "strength"
    data = inputs()
    data["0"].loc["2020-12-31", "relative_strength"] = np.nan
    with pytest.raises(ValueError, match="Missing relative-strength"):
        obj.SignalEngine().generate_target_panel(data)
