"""Timing and state boundaries for the local native-account regime research."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research/topk_dropout_native_20261106_v1"))
from regime_research import BASELINE, POOL, choose_plan, market_states


def test_state_classifier_distinguishes_trend_pullback_and_high_risk():
    dates = pd.bdate_range("2022-01-01", periods=300)
    trend = pd.Series(np.linspace(100, 150, 300), index=dates)
    assert market_states(trend, dates[-1:]).state.iloc[0] == "trend"
    pullback = pd.Series(np.r_[np.full(220, 100), np.full(59, 120), np.full(21, 119)], index=dates)
    assert market_states(pullback, dates[-1:]).state.iloc[0] == "range"
    below_average = trend.copy()
    below_average.iloc[-1] = 80
    assert market_states(below_average, dates[-1:]).state.iloc[0] == "risk"
    volatile = pd.Series(np.r_[np.full(279, 100), 200 + 20 * np.sin(np.arange(21))], index=dates)
    assert market_states(volatile, dates[-1:]).state.iloc[0] == "risk"


def test_selector_bootstraps_and_cannot_read_future_native_returns():
    dates = pd.date_range("2023-01-31", periods=18, freq="ME")
    history = pd.DataFrame({name: np.full(18, -0.01) for name in POOL}, index=dates)
    history[BASELINE] = 0.01
    history["riskadj"] = 0.04
    history["state"] = "trend"
    states = pd.DataFrame({"state": "trend"}, index=dates)
    original = choose_plan(states, history)
    assert original[10]["learned"] == BASELINE
    assert original[11]["learned"] == "riskadj"
    changed = history.copy()
    changed.loc[dates[12]:, "riskadj"] = -100
    changed.loc[dates[12]:, BASELINE] = 100
    assert choose_plan(states, changed)[:12] == original[:12]


def test_selector_requires_improvement_margin_over_incumbent():
    dates = pd.date_range("2023-01-31", periods=12, freq="ME")
    history = pd.DataFrame({name: np.full(12, 0.01) for name in POOL}, index=dates)
    history["riskadj"] = 0.011
    history["state"] = "range"
    states = pd.DataFrame({"state": "range"}, index=dates[-1:])
    assert choose_plan(states, history)[0]["learned"] == BASELINE
