"""Offline boundary tests for the independent split helper."""

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.splits import purged_forward_split


@pytest.mark.parametrize(
    ("horizon", "train", "purged", "test", "incomplete"),
    [
        (1, [0, 1, 2], [3], [4, 5, 6], [7]),
        (2, [0, 1], [2, 3], [4, 5], [6, 7]),
    ],
)
def test_cutoff_includes_endpoint_and_purges_crossing_labels(
    horizon, train, purged, test, incomplete
):
    dates = pd.date_range("2023-01-02", periods=8, freq="B")
    split = purged_forward_split(dates, horizon, dates[3])
    for name, expected in (
        ("train", train), ("purged", purged), ("test", test),
        ("incomplete", incomplete),
    ):
        assert np.flatnonzero(getattr(split, name)).tolist() == expected
    assert all(
        sum(getattr(split, name).astype(int) for name in ("train", "purged", "test", "incomplete")) == 1
    )


def test_non_trading_day_cutoff_and_aware_timezone_conversion():
    dates = pd.date_range("2023-01-02", periods=8, freq="B", tz="America/New_York")
    # Saturday cutoff; Thursday's endpoint is Friday, Friday's is Monday.
    split = purged_forward_split(dates, 1, pd.Timestamp("2023-01-07 12:00", tz="UTC"))
    assert split.train[dates[3]]
    assert split.purged[dates[4]]
    assert split.test[dates[5]]


def test_session_close_cutoff_is_an_exact_timestamp():
    dates = pd.date_range("2023-01-02 16:00", periods=8, freq="B", tz="America/New_York")
    split = purged_forward_split(dates, 1, dates[3])
    assert split.train[dates[2]]  # ends exactly at the 16:00 cutoff
    assert split.purged[dates[3]]
    assert split.test[dates[4]]


@pytest.mark.parametrize("horizon", [0, -1, True, 1.5, "1", 8])
def test_rejects_invalid_horizon(horizon):
    with pytest.raises(ValueError):
        purged_forward_split(pd.date_range("2023-01-01", periods=8), horizon, "2023-01-04")


@pytest.mark.parametrize(
    "calendar",
    [
        ["2023-01-01", "2023-01-02"],
        pd.DatetimeIndex(["2023-01-02", "2023-01-01"]),
        pd.DatetimeIndex(["2023-01-01", "2023-01-01"]),
        pd.DatetimeIndex(["2023-01-01", None]),
    ],
)
def test_rejects_invalid_calendar(calendar):
    with pytest.raises(ValueError):
        purged_forward_split(calendar, 1, "2023-01-01")


@pytest.mark.parametrize("cutoff", [None, 0, "not a date", "NaT", "2022-12-31", "2023-01-08"])
def test_rejects_invalid_or_outside_cutoff(cutoff):
    with pytest.raises(ValueError):
        purged_forward_split(pd.date_range("2023-01-01", periods=8), 1, cutoff)


def test_rejects_mixed_timezone_awareness():
    with pytest.raises(ValueError, match="timezone"):
        purged_forward_split(pd.date_range("2023-01-01", periods=8, tz="UTC"), 1, "2023-01-04")
