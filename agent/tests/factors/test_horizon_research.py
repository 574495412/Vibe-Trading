"""Information-clock and missing-data boundaries for horizon research."""

import numpy as np
import pandas as pd
import pytest
import importlib.util
from pathlib import Path
import subprocess
import sys

from src.factors.horizon_research import (
    apply_weights, causal_regime_weights, decision_calendar, forward_labels, market_states,
)


def test_labels_censor_missing_interiors_and_event_intervals():
    dates = pd.bdate_range("2024-01-01", periods=12)
    prices = pd.DataFrame({"a": np.arange(12) + 10.0, "b": np.arange(12) + 20.0}, index=dates)
    prices.loc[dates[2], "a"] = np.nan
    events = [{"symbol": "b", "date": str(dates[4].date()), "kind": "merger"}]
    labels = forward_labels(prices, 3, events)
    assert pd.isna(labels.loc[dates[0], "a"])  # finite endpoints, missing interior
    assert pd.isna(labels.loc[dates[1], "b"])
    assert pd.isna(labels.loc[dates[3], "b"])
    assert labels.loc[dates[4], "b"] == pytest.approx(27 / 24 - 1)  # event at t already observed
    assert labels.tail(3).isna().all().all()


def test_native_execution_calendar_has_prior_close_and_exact_h_session_stride():
    dates = pd.bdate_range("2024-01-01", periods=31)
    decide, execute = decision_calendar(dates, str(dates[3].date()), 5)
    np.testing.assert_array_equal(dates.get_indexer(execute) - dates.get_indexer(decide), 1)
    np.testing.assert_array_equal(np.diff(dates.get_indexer(execute)), 5)
    assert execute[-1] < dates[-1]


def test_learner_waits_for_label_maturity_and_future_perturbations_do_not_change_prefix():
    dates = pd.bdate_range("2024-01-01", periods=101)
    columns = list("abcdef")
    scores = {
        "good": pd.DataFrame(np.tile(np.arange(6), (101, 1)), index=dates, columns=columns),
        "bad": pd.DataFrame(np.tile(-np.arange(6), (101, 1)), index=dates, columns=columns),
    }
    labels = scores["good"] / 100
    states = pd.Series("trend", index=dates)
    decisions = dates[::5]
    weights, logs = causal_regime_weights(scores, labels, states, decisions, 5)
    assert weights.iloc[6].sum() == 0  # only 5 fully matured, embargoed labels
    assert weights.iloc[7].good == pytest.approx(1)
    assert (logs.last_label_end.dropna() < logs.last_label_end.dropna().index).all()
    changed = labels.copy()
    changed.loc[dates[60]:] *= -1
    w2, _ = causal_regime_weights(scores, changed, states, decisions, 5)
    pd.testing.assert_frame_equal(weights.loc[:dates[60]], w2.loc[:dates[60]])
    # Future truncation must preserve sampling anchors, labels and weights.
    w3, _ = causal_regime_weights(
        {n: f.iloc[:66] for n, f in scores.items()}, labels.iloc[:66], states.iloc[:66], decisions[:13], 5,
    )
    pd.testing.assert_frame_equal(weights.iloc[:13], w3)


def test_future_market_data_cannot_change_observed_state_and_warmup_is_unknown():
    dates = pd.bdate_range("2024-01-01", periods=300)
    price = pd.Series(np.linspace(100, 150, 300), index=dates)
    original = market_states(price)
    assert original.state.iloc[:199].isna().all()
    assert original.state.iloc[-1] == "trend"
    price.iloc[250:] *= 0.2
    pd.testing.assert_frame_equal(original.iloc[:250], market_states(price).iloc[:250])
    assert market_states(price).state.iloc[250] == "risk"


def test_zero_weight_missing_alpha_does_not_poison_active_signal():
    dates = pd.bdate_range("2024-01-01", periods=3)
    score = pd.DataFrame([[1., 2., 3.]] * 3, index=dates)
    weights = pd.DataFrame({"good": [1., 0., 1.], "missing": 0.}, index=dates)
    result = apply_weights({"good": score, "missing": score * np.nan}, weights, score)
    pd.testing.assert_series_equal(result.iloc[0], score.rank(axis=1, pct=True).iloc[0])
    pd.testing.assert_series_equal(result.iloc[1], score.iloc[1])


def test_duplicate_calendar_and_misaligned_scores_are_rejected():
    dates = pd.bdate_range("2024-01-01", periods=10)
    score = pd.DataFrame(np.ones((10, 5)), index=dates)
    with pytest.raises(ValueError, match="unique sorted"):
        forward_labels(pd.concat([score, score.iloc[-1:]]), 2)
    with pytest.raises(ValueError, match="axes"):
        causal_regime_weights({"a": score.iloc[:-1]}, score, pd.Series("trend", index=dates), dates[::2], 2)


def test_signal_engine_missing_decision_flattens_stale_holdings_and_ties_are_stable():
    path = Path(__file__).resolve().parents[2] / "research/horizon_regime_rd_20261107_v1/signal_engine.py"
    spec = importlib.util.spec_from_file_location("horizon_signal_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.TOP_K = 2
    dates = pd.bdate_range("2024-01-01", periods=6)
    data = {s: pd.DataFrame({"score_21_fixed": [1., np.nan, np.nan, np.nan, 2., np.nan],
                             "decision_21": [1, 0, 1, 0, 1, 0]}, index=dates) for s in ["c", "b", "a"]}
    original = module.SignalEngine().generate(data)
    assert original["a"].iloc[0] == original["b"].iloc[0] == 0.5
    assert original["c"].iloc[0] == 0
    assert all(series.iloc[2:4].eq(0).all() for series in original.values())
    shortened = module.SignalEngine().generate({s: f.iloc[:4] for s, f in data.items()})
    for symbol in original:
        pd.testing.assert_series_equal(original[symbol].iloc[:4], shortened[symbol])


def test_research_runner_import_cannot_initialize_project_config_before_isolation():
    folder = Path(__file__).resolve().parents[2] / "research/horizon_regime_rd_20261107_v1"
    program = "import sys; sys.path.insert(0, sys.argv[1]); import run_native; assert 'src.config.accessor' not in sys.modules"
    result = subprocess.run([sys.executable, "-c", program, str(folder)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
