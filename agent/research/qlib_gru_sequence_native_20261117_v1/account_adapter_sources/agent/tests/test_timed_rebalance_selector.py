"""Explicit execution clock for native holdings-aware conditional admission."""

import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine


def case():
    dates = pd.bdate_range("2024-06-03", periods=5)
    frames = {s: pd.DataFrame({"open": 100., "close": 100.}, index=dates) for s in ["A.US", "B.US"]}
    cfg = {"codes": list(frames), "initial_cash": 1000, "position_adjustment": "rebalance",
        "us_whole_shares": True, "slippage_us": 0,
        "rebalance_mask": [str(d.date()) for d in dates[1:3]]}
    return dates, cfg, frames


class Loader:
    def __init__(self, frames):
        self.frames = frames

    def fetch(self, *args, **kwargs):
        return self.frames


def test_timed_selector_gets_execution_clock_lagged_scores_and_funded_holdings(tmp_path):
    dates, cfg, frames = case()
    calls = []

    class Signal:
        def generate(self, data):
            return {"A.US": pd.Series([.8, .2, .9, .9, .9], index=dates),
                "B.US": pd.Series([.1, .7, .1, .1, .1], index=dates)}

        def select_rebalance_targets(self, scores, held):
            raise AssertionError("Timed interface takes precedence when explicitly supplied")

        def select_rebalance_targets_at(self, scores, held, timestamp):
            calls.append((timestamp, scores.copy(), held))
            return {"A.US": .5}

    GlobalEquityEngine(cfg).run_backtest(cfg, Loader(frames), Signal(), tmp_path)
    assert calls == [(dates[1], {"A.US": .8, "B.US": .1}, frozenset()),
                     (dates[2], {"A.US": .2, "B.US": .7}, frozenset({"A.US"}))]


@pytest.mark.parametrize("kind", ["not_callable", "target_panel", "hold_mode"])
def test_timed_selector_rejects_incompatible_contract(tmp_path, kind):
    dates, cfg, frames = case()

    class Signal:
        def generate(self, data):
            return {s: pd.Series(1., index=dates) for s in data}

        def select_rebalance_targets_at(self, scores, held, timestamp):
            return {"A.US": 1.}

    signal = Signal()
    if kind == "not_callable":
        signal.select_rebalance_targets_at = 1
    elif kind == "target_panel":
        signal.generate_target_panel = lambda data: pd.DataFrame(0., index=dates, columns=list(data))
    else:
        cfg.pop("rebalance_mask")
        cfg["position_adjustment"] = "hold"
    with pytest.raises(ValueError, match="select_rebalance_targets"):
        GlobalEquityEngine(cfg).run_backtest(cfg, Loader(frames), signal, tmp_path)
