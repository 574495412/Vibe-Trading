"""Data-grid checks for the retrospective diagnostic."""

import numpy as np
import pandas as pd
import pytest

from research.core_factor_price_diagnostic.run import common_events, daily_inputs


def test_daily_grid_keeps_incomplete_day_unknown():
    index = pd.date_range("2025-01-01", periods=576, freq="5min", tz="UTC")
    frame = pd.DataFrame({"close": np.arange(len(index)) + 100.0,
                          "volume": np.ones(len(index)), "price_usable": True}, index=index)
    calendar = pd.date_range("2025-01-01", periods=2, freq="D", tz="UTC")
    full = daily_inputs(frame, calendar)
    assert full.iloc[0]["close"] == 387
    assert full.iloc[0]["volume"] == 288
    missing = daily_inputs(frame.drop(index[30]), calendar)
    assert np.isnan(missing.iloc[0]["close"])
    assert missing.iloc[1]["close"] == 675
    unusable = frame.copy()
    unusable.loc[index[575], "price_usable"] = False
    assert pd.isna(daily_inputs(unusable, calendar).iloc[1]["close"])


def test_duplicate_and_unzoned_labels_are_rejected():
    index = pd.date_range("2025-01-01", periods=2, freq="5min", tz="UTC")
    frame = pd.DataFrame({"close": 1.0, "volume": 1.0, "price_usable": True}, index=index)
    with pytest.raises(ValueError, match="unique and ordered"):
        daily_inputs(pd.concat([frame, frame]), index[:1])
    frame.index = frame.index.tz_localize(None)
    with pytest.raises(ValueError, match="UTC index"):
        daily_inputs(frame, index[:1])


def test_common_sample_requires_all_factors_and_identical_assets():
    rows = pd.DataFrame([
        {"signal_close_day": "a", "factor": "one", "ic": 0.1, "paired_symbols": "A,B"},
        {"signal_close_day": "a", "factor": "two", "ic": 0.2, "paired_symbols": "A,B"},
        {"signal_close_day": "b", "factor": "one", "ic": 0.1, "paired_symbols": "A,B"},
        {"signal_close_day": "b", "factor": "two", "ic": 0.2, "paired_symbols": "A,C"},
        {"signal_close_day": "c", "factor": "one", "ic": 0.1, "paired_symbols": "A,B"},
        {"signal_close_day": "c", "factor": "two", "ic": np.nan, "paired_symbols": "A,B"},
    ])
    assert set(common_events(rows, 2)["signal_close_day"]) == {"a"}
