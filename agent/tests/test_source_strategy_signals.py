"""Causal target semantics for complete externally sourced rule families."""

from pathlib import Path
import importlib.util
import numpy as np
import pandas as pd


def engine(mode):
    path = Path(__file__).parents[1] / "research/source_strategy_rd_20261106_v1/signal_template.py"
    spec = importlib.util.spec_from_file_location("source_strategy_signal_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.MODE = mode
    return mod.SignalEngine()


def test_faber_waits_for_ten_completed_months_and_keeps_equality_state():
    dates = pd.date_range("2020-01-31", periods=23, freq="ME")
    frame = pd.DataFrame({"total_return": [1.0] * 9 + [2.0] * 11 + [1.0] * 3, "month_end": 1}, index=dates)
    values = engine("FABER").generate({"A": frame})["A"]
    assert values.iloc[:9].eq(0).all()
    assert values.iloc[9:20].eq(1).all()  # last equal-price mean retains long
    assert values.iloc[20:].eq(0).all()


def test_paired_tie_goes_to_defensive_role_and_months_without_decisions_hold():
    dates = pd.bdate_range("2024-01-02", periods=130)
    a = pd.DataFrame({"total_return": 1.0, "quarter_decision": 0, "selection_role": 1}, index=dates)
    b = a.assign(selection_role=0).copy()
    for f in [a, b]:
        f.loc[dates[[60, 120]], "quarter_decision"] = 1
    a.loc[dates[90] :, "total_return"] = 2.0
    result = engine("PAIRED").generate({"A": a, "B": b})
    assert result["B"].iloc[60:120].eq(1).all()
    assert result["A"].iloc[:120].eq(0).all()
    assert result["A"].iloc[120:].eq(1).all()


def test_future_prices_cannot_change_past_target_arrays():
    dates = pd.bdate_range("2020-01-01", periods=800)
    rng = np.random.default_rng(20261106)
    frames = {
        s: pd.DataFrame(
            {
                "total_return": np.exp(np.cumsum(rng.normal(0, 0.01, len(dates)))),
                "month_end": 0,
                "quarter_decision": 0,
                "selection_role": i,
            },
            index=dates,
        )
        for i, s in enumerate(["A", "B"])
    }
    ends = dates[:-1][dates[:-1].month != dates[1:].month]
    for f in frames.values():
        f.loc[ends, "month_end"] = 1
        f.loc[[d for d in ends if d.month in [2, 5, 8, 11]], "quarter_decision"] = 1
    for mode in ["FABER", "PAIRED"]:
        full = engine(mode).generate(frames)
        for last in [350, 500, 650]:
            prefix = engine(mode).generate({s: f.iloc[: last + 1] for s, f in frames.items()})
            for s in frames:
                pd.testing.assert_series_equal(prefix[s], full[s].iloc[: last + 1])
