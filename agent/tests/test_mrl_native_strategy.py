import importlib.util
from pathlib import Path

import pandas as pd


def strategy():
    path = Path(__file__).parents[1] / "research/bensdorp_mrl_native_20261113_v1/mrl_signal_engine.py"
    spec = importlib.util.spec_from_file_location("mrl_native_test", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module.SignalEngine()


def bars():
    return {s: dict(close=100., mrl_candidate=1., mrl_rsi3=rsi, mrl_limit=96., mrl_stop=84., mrl_target=98.88)
            for s, rsi in [("B.US", 10), ("A.US", 10), ("C.US", 20)]}


def position(age, size=10):
    return dict(size=size, held_bars=age, campaign=dict(id="old", metadata=dict(trigger=96., stop=84., target=103.)))


def test_source_rsi_priority_ties_source_anchor_and_risk_cap():
    requests = strategy().plan_cash_day_orders(bars(), dict(positions={}, equity=10000., available_cash=10000.), pd.Timestamp("2023-03-31"))
    assert [r["symbol"] for r in requests] == ["A.US", "B.US", "C.US"]
    assert all(r["price"] == 96. and r["quantity"] == 10 and r["metadata"]["stop"] == 84. for r in requests)
    # Position size uses prior-close NAV and planned trigger, not next open or
    # current available cash. Actual cash fitting belongs to the native owner.
    requests = strategy().plan_cash_day_orders(bars(), dict(positions={}, equity=10000., available_cash=0.), pd.Timestamp("2023-03-31"))
    assert all(r["quantity"] == 10 for r in requests)


def test_fourth_bar_predeclared_close_retains_standing_stop_and_actual_quantity():
    requests = strategy().plan_cash_day_orders(bars(), dict(positions={"A.US": position(3, 7)}, equity=10000., available_cash=1000.), pd.Timestamp("2023-04-03"))
    exits = [r for r in requests if r["symbol"] == "A.US"]
    assert [(r["kind"], r["quantity"]) for r in exits] == [("sell_stop", 7), ("sell_close", 7)]
    assert exits[0]["price"] == 84. and all(r["campaign_id"] == "old" for r in exits)


def test_close_profit_schedules_next_open_instead_of_intraday_target_fill():
    source = bars(); source["A.US"]["close"] = 104.
    requests = strategy().plan_cash_day_orders(source, dict(positions={"A.US": position(3)}, equity=10000., available_cash=1000.), pd.Timestamp("2023-04-03"))
    exits = [r for r in requests if r["symbol"] == "A.US"]
    assert len(exits) == 1 and exits[0]["kind"] == "sell_open"
