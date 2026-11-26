"""Native source-vintage, missingness and decision-clock contract checks."""

from io import StringIO
from pathlib import Path
import zipfile

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.alfred_policy_uncertainty import load_epu_vintage_archive, epu_uncertainty_states


def archive(tmp_path, *, series="USEPUINDXD", duplicate=False, wrong_unit=False, future=False):
    vintages = ["2023-03-30", "2023-04-30"]
    index = pd.date_range("2023-03-01", "2023-03-31")
    frame = pd.DataFrame({"observation_date": index.strftime("%Y-%m-%d"),
                          "USEPUINDXD_20230330": ["100"] * 30 + [""],
                          "USEPUINDXD_20230430": ["101"] * 31})
    if duplicate:
        frame.loc[1, "observation_date"] = frame.loc[0, "observation_date"]
    if future:
        frame.loc[30, "USEPUINDXD_20230330"] = "500"
    readme = f"""Series ID: {series}
Output Format: Observations by Vintage Date, All Observations
Units
{'Percent' if wrong_unit else 'Index'} 2014-03-27 Current
Frequency
Daily, 7-Day 2014-03-27 Current
Seasonal Adjustment
Not Seasonally Adjusted 2014-03-27 Current
Vintage Dates Specified:
----------
2023-03-30
2023-04-30
----------
"""
    path = tmp_path / "test.zip"
    with zipfile.ZipFile(path, "w") as output:
        output.writestr("README.txt", readme)
        output.writestr("vintages_starting_2023-03-30.csv", frame.to_csv(index=False))
    return path, vintages


def load(path, vintages):
    return load_epu_vintage_archive(path, expected_vintages=vintages,
                                   observation_start="2023-03-01", observation_end="2023-04-01")


def test_exact_vintages_and_omitted_all_unknown_tail(tmp_path):
    path, vintages = archive(tmp_path)
    observed = load(path, vintages)
    assert len(observed) == 31 and observed.index[-1] == pd.Timestamp("2023-03-31")
    assert observed.iloc[0].tolist() == [100, 101]
    assert np.isnan(observed.iloc[-1, 0])  # Unknown first vintage is never101.


@pytest.mark.parametrize("options", [dict(series="USEPUINDXM"), dict(wrong_unit=True), dict(duplicate=True), dict(future=True)])
def test_wrong_series_unit_grid_or_future_observation_rejected(tmp_path, options):
    path, vintages = archive(tmp_path, **options)
    with pytest.raises(ValueError):
        load(path, vintages)


def test_requested_vintage_manifest_not_ignored(tmp_path):
    path, vintages = archive(tmp_path)
    with pytest.raises(ValueError, match="vintage"):
        load(path, ["2023-03-30", "2023-05-01"])


def state_fixture():
    frame = pd.DataFrame(100.0, index=pd.date_range("2022-01-01", "2023-06-01"),
                         columns=["2023-03-30", "2023-04-27"])
    decisions = pd.DataFrame([dict(decision="2023-03-31", decision_at="2023-03-31T20:00:00Z"),
                              dict(decision="2023-04-28", decision_at="2023-04-28T20:00:00Z")])
    return frame, decisions


def test_calendar_means_include_weekends_and_equal_is_cool():
    frame, decisions = state_fixture()
    result = epu_uncertainty_states(frame, decisions.iloc[:1])
    row = result.iloc[0]
    assert row.state_known and not row.uncertainty_high
    assert (row.recent_count, row.preceding_count) == (30, 365)
    assert row.source_window_end == "2023-03-24"
    frame.loc["2023-03-18", "2023-03-30"] = 160  # Saturday counts.
    row = epu_uncertainty_states(frame, decisions.iloc[:1]).iloc[0]
    assert row.state_known and row.uncertainty_high and row.recent_mean == 102


def test_one_unknown_or_absent_exact_vintage_never_falls_back():
    frame, decisions = state_fixture()
    frame.loc["2023-03-20", "2023-03-30"] = np.nan
    result = epu_uncertainty_states(frame, decisions)
    assert not result.iloc[0].state_known and result.iloc[1].state_known
    # Today's/later historical revision cannot replace missing original state.
    frame["2026-11-12"] = 999
    pd.testing.assert_frame_equal(result, epu_uncertainty_states(frame, decisions), check_exact=True)
    assert not epu_uncertainty_states(frame.drop(columns="2023-03-30"), decisions).iloc[0].state_known


def test_future_values_and_later_vintages_do_not_change_prior_state():
    frame, decisions = state_fixture()
    old = epu_uncertainty_states(frame, decisions.iloc[:1])
    frame.loc["2023-03-25":, "2023-03-30"] = -999
    frame["2023-04-27"] = np.nan
    pd.testing.assert_frame_equal(old, epu_uncertainty_states(frame, decisions.iloc[:1]), check_exact=True)


def test_zero_is_observed_but_empty_or_zero_history_is_unknown():
    frame, decisions = state_fixture()
    frame.loc["2023-02-23":"2023-03-24", "2023-03-30"] = 0
    row = epu_uncertainty_states(frame, decisions.iloc[:1]).iloc[0]
    assert row.state_known and row.recent_mean == 0 and not row.uncertainty_high
    frame["2023-03-30"] = 0
    assert not epu_uncertainty_states(frame, decisions.iloc[:1]).iloc[0].state_known


def test_vintage_clock_must_precede_decision_and_naive_clock_rejected():
    frame, decisions = state_fixture()
    decisions.loc[0, "decision_at"] = "2023-03-31T05:00:00Z"  # Before01Chicago.
    assert not epu_uncertainty_states(frame, decisions.iloc[:1]).iloc[0].state_known
    decisions.loc[0, "decision_at"] = "2023-03-31T16:00:00"
    with pytest.raises(ValueError, match="timezone"):
        epu_uncertainty_states(frame, decisions.iloc[:1])
