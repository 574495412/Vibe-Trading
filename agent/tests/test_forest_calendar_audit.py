"""Regression for a signal formed on the final native quote before delisting."""

import importlib.util
from pathlib import Path

import pandas as pd


def test_final_quote_signal_is_not_an_executable_next_calendar_bar(tmp_path):
    path = Path(__file__).resolve().parents[1] / "research/us_macro_forest_native_20261112_v1/calendar_score_audit.py"
    spec = importlib.util.spec_from_file_location("forest_calendar", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    a = pd.DataFrame(
        dict(decision_monthly=[0, 1], score=[float("nan"), 0.99]), index=pd.to_datetime(["2026-01-29", "2026-01-30"])
    )
    b = pd.DataFrame(
        dict(decision_monthly=[0, 1, 0], score=[float("nan"), 0.8, float("nan")]),
        index=pd.to_datetime(["2026-01-29", "2026-01-30", "2026-02-02"]),
    )
    for symbol, frame in {"A.US": a, "B.US": b}.items():
        pd.DataFrame({"trade_date": frame.index}).to_csv(tmp_path / ("ohlcv_" + symbol + ".csv"), index=False)
    scores, gaps = module.aligned_selector_scores(
        {"A.US": a, "B.US": b}, {"2026-02-02": "2026-01-30"}, "score", tmp_path
    )
    assert "A.US" not in scores["2026-02-02"] and scores["2026-02-02"]["B.US"] > 0
    assert gaps[0]["shifted_signal_source"] == "2026-01-29" and gaps[0]["lagged_strength"] == 0
