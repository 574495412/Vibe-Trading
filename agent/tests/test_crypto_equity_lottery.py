"""Causal monthly combinations and fair same-pool sizing, no financial claims."""

import importlib.util
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

FILE = Path(__file__).resolve().parents[1] / "research/crypto_equity_lottery_20261110_v4/signal_engine.py"


def load():
    spec = importlib.util.spec_from_file_location("lottery_test_signal", FILE)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def inputs(n):
    dates = pd.bdate_range("2020-12-01", "2021-04-30")
    periods = pd.Series(dates.to_period("M"), index=dates)
    return {
        str(i): pd.DataFrame(
            {
                "month_end": periods.ne(periods.shift(-1)),
                "active": dates >= "2020-12-31",
                "pool_member": 1,
                "riskadj_score": n - i,
                "max7_score": i,
                "salience_score": (i + 2) % n,
                "allocation_weight": 1 / n,
            },
            index=dates,
        )
        for i in range(n)
    }


@pytest.mark.parametrize("market,n,budget,slots", [("US", 5, 1, 2), ("HK", 10, 0.8, 3)])
@pytest.mark.parametrize("policy", ["momentum", "maxblend", "salienceblend"])
def test_fixed_budget_monthly_clock_tie_break_and_future_prefix(market, n, budget, slots, policy):
    obj = load()
    obj.MARKET = market
    obj.POLICY = policy
    data = inputs(n)
    panel = obj.SignalEngine().generate_target_panel(data)
    assert panel.loc[:"2020-12-30"].eq(0).all().all()
    assert np.allclose(panel.loc["2020-12-31":].sum(axis=1), budget)
    assert panel.loc["2020-12-31":].gt(0).sum(axis=1).eq(slots).all()
    cut = data["0"].index.get_loc("2021-03-15") + 1
    short = obj.SignalEngine().generate_target_panel({s: f.iloc[:cut] for s, f in data.items()})
    pd.testing.assert_frame_equal(short, panel.iloc[:cut])
    for f in data.values():
        f.loc["2021-03-16":, ["riskadj_score", "max7_score", "salience_score"]] *= -10
    pd.testing.assert_frame_equal(obj.SignalEngine().generate_target_panel(data).iloc[:cut], panel.iloc[:cut])
    if policy == "maxblend":
        assert panel.loc["2020-12-31"].gt(0).index[panel.loc["2020-12-31"].gt(0)].tolist() == [
            str(i) for i in range(slots)
        ]


def test_common_eligibility_does_not_turn_missing_new_factor_into_neutral():
    obj = load()
    obj.POLICY = "maxblend"
    data = inputs(5)
    for s in ["0", "1", "2", "3"]:
        data[s].loc["2020-12-31", "salience_score"] = np.nan
    assert obj.SignalEngine().generate_target_panel(data).loc["2020-12-31"].eq(0).all()


def test_fixed_us_core_uses_input_weights_and_reference_not_selected():
    obj = load()
    data = inputs(5)
    for s, f in data.items():
        f["allocation_weight"] = 0.5 if s in ["0", "1"] else 0
    panel = obj.SignalEngine().generate_target_panel(data)
    assert panel.loc["2020-12-31"].tolist() == [0.5, 0.5, 0, 0, 0]
    data["4"] = data["4"].iloc[1:]
    with pytest.raises(ValueError, match="complete"):
        obj.SignalEngine().generate_target_panel(data)
