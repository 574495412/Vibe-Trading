"""Availability boundaries for the independent PIT membership view."""

import pandas as pd
import pytest

from research.high_quality_factors.membership import membership_at_close


def test_unknown_late_and_known_members_are_distinguished():
    dates = pd.date_range("2024-01-02 16:00", periods=2, freq="B", tz="America/New_York")
    status = pd.DataFrame(
        {"a": pd.array([True, True], dtype="boolean"),
         "b": pd.array([False, pd.NA], dtype="boolean"),
         "c": pd.array([True, True], dtype="boolean")}, index=dates
    )
    times = pd.DataFrame(
        {"a": [dates[0].tz_convert("UTC"), dates[1] + pd.Timedelta(seconds=1)],
         "b": [dates[0] - pd.Timedelta(days=1), pd.NaT],
         "c": [pd.NaT, dates[1]]}, index=dates
    )
    view = membership_at_close(status, times)
    assert view.eligible.to_numpy().tolist() == [[True, False, False], [False, False, True]]
    assert view.reason.to_numpy().tolist() == [
        ["known_member", "known_nonmember", "missing_known_at"],
        ["known_after_close", "unknown_membership", "known_member"],
    ]


def test_future_record_does_not_change_prior_signal():
    dates = pd.date_range("2024-01-02 16:00", periods=3, freq="B", tz="UTC")
    values = pd.DataFrame({"a": [True, True, True]}, index=dates, dtype="boolean")
    times = pd.DataFrame({"a": dates}, index=dates)
    before = membership_at_close(values, times).eligible
    altered = values.copy()
    altered.iloc[-1, 0] = False
    pd.testing.assert_frame_equal(membership_at_close(altered, times).eligible.iloc[:-1], before.iloc[:-1])


def test_rejects_naive_or_misaligned_inputs():
    dates = pd.date_range("2024-01-02 16:00", periods=2, tz="UTC")
    values = pd.DataFrame({"a": [True, False]}, index=dates, dtype="boolean")
    times = pd.DataFrame({"a": [pd.Timestamp("2024-01-01"), dates[1]]}, index=dates)
    with pytest.raises(ValueError, match="timezone-aware"):
        membership_at_close(values, times)
    with pytest.raises(ValueError, match="identical"):
        membership_at_close(values, times.iloc[::-1])
    with pytest.raises(ValueError, match="boolean"):
        membership_at_close(values.astype(int), times)
    with pytest.raises(ValueError, match="calendar"):
        membership_at_close(values.set_axis(dates.tz_localize(None)), times)


def test_rejects_two_close_rows_on_same_session_date():
    dates = pd.DatetimeIndex(["2024-01-02 16:00Z", "2024-01-02 17:00Z"])
    values = pd.DataFrame({"a": [True, True]}, index=dates, dtype="boolean")
    times = pd.DataFrame({"a": dates}, index=dates)
    with pytest.raises(ValueError, match="at most one close"):
        membership_at_close(values, times)


def test_typed_timestamp_path_matches_scalar_path_at_nanosecond_boundaries():
    dates = pd.date_range("2024-03-08 16:00", periods=4, freq="B", tz="America/New_York")
    values = pd.DataFrame({"a": pd.array([True, False, True, pd.NA], dtype="boolean"),
                           "b": pd.array([True, True, pd.NA, False], dtype="boolean")}, index=dates)
    times = pd.DataFrame({"a": [dates[0], dates[1] + pd.Timedelta(nanoseconds=1), pd.NaT, dates[3]],
                          "b": [dates[0] - pd.Timedelta(nanoseconds=1), dates[1], pd.NaT, dates[3]]}, index=dates)
    typed = membership_at_close(values, times)
    scalar = membership_at_close(values, times.astype(object))
    pd.testing.assert_frame_equal(typed.eligible, scalar.eligible)
    pd.testing.assert_frame_equal(typed.reason, scalar.reason)
