"""External-calendar comparison, tested against explicit historical dates.

Known Jan 9, 2025 closure: NYSE regulatory memorandum
https://www.nyse.com/publicdocs/nyse/markets/american-options/rule-interpretations/2025/National_Day_of_Mourning_20250102.pdf
Additional dates test DST, Black Friday early close, and Sandy closures. These
are narrow checks of the third-party reference, not a full exchange audit.
"""

import importlib.util

import pandas as pd
import pytest

from research.high_quality_factors import calendar_check


HAS_CALENDAR = importlib.util.find_spec("exchange_calendars") is not None
requires_calendar = pytest.mark.skipif(not HAS_CALENDAR, reason="pinned optional calendar dependency unavailable")


def _new_york_sessions(dates, close_times=None):
    close_times = close_times or ["16:00"] * len(dates)
    closes = pd.DatetimeIndex([f"{day} {clock}" for day, clock in zip(dates, close_times)], tz="America/New_York")
    opens = pd.Series(pd.DatetimeIndex([f"{day} 09:30" for day in dates], tz="America/New_York"), index=closes)
    return closes, opens


@requires_calendar
def test_dst_transition_compares_actual_instants_not_fixed_utc_offset():
    closes, opens = _new_york_sessions(["2024-03-08", "2024-03-11"])
    receipt = calendar_check.check_xnys_calendar(closes, opens, start="2024-03-08", end="2024-03-11")
    assert receipt["calendar"] == "XNYS"
    assert receipt["reference_version"] == "4.13.2"
    assert receipt["sessions"] == 2
    assert len(receipt["schedule_sha256"]) == 64
    assert receipt["exchange_source_verification"] == "not_established"
    assert opens.iloc[0].tz_convert("UTC").hour == 14
    assert opens.iloc[1].tz_convert("UTC").hour == 13


@requires_calendar
def test_black_friday_is_early_close():
    closes, opens = _new_york_sessions(["2024-11-27", "2024-11-29"], ["16:00", "13:00"])
    assert calendar_check.check_xnys_calendar(closes, opens, start="2024-11-27", end="2024-11-29")["sessions"] == 2
    bad, bad_open = _new_york_sessions(["2024-11-27", "2024-11-29"])
    with pytest.raises(ValueError, match="close instants"):
        calendar_check.check_xnys_calendar(bad, bad_open, start="2024-11-27", end="2024-11-29")


@requires_calendar
@pytest.mark.parametrize("start,end,dates", [
    ("2012-10-26", "2012-10-31", ["2012-10-26", "2012-10-31"]),
    ("2025-01-08", "2025-01-10", ["2025-01-08", "2025-01-10"]),
])
def test_unexpected_closures_do_not_become_sessions(start, end, dates):
    closes, opens = _new_york_sessions(dates)
    assert calendar_check.check_xnys_calendar(closes, opens, start=start, end=end)["sessions"] == 2
    forged_dates = ["2025-01-08", "2025-01-09", "2025-01-10"]
    if start.startswith("2025"):
        forged, forged_open = _new_york_sessions(forged_dates)
        with pytest.raises(ValueError, match="session dates"):
            calendar_check.check_xnys_calendar(forged, forged_open, start=start, end=end)


@requires_calendar
def test_missing_session_and_wrong_open_fail():
    closes, opens = _new_york_sessions(["2024-03-08", "2024-03-11"])
    with pytest.raises(ValueError, match="session dates"):
        calendar_check.check_xnys_calendar(closes[:1], opens.iloc[:1], start="2024-03-08", end="2024-03-11")
    opens.iloc[1] += pd.Timedelta(minutes=1)
    with pytest.raises(ValueError, match="opening instants"):
        calendar_check.check_xnys_calendar(closes, opens, start="2024-03-08", end="2024-03-11")


def test_missing_dependency_fails_closed(monkeypatch):
    closes, opens = _new_york_sessions(["2024-03-08"])
    original = calendar_check.importlib.import_module

    def fail(name):
        if name == "exchange_calendars":
            raise ModuleNotFoundError("simulated missing calendar")
        return original(name)

    monkeypatch.setattr(calendar_check.importlib, "import_module", fail)
    with pytest.raises(RuntimeError, match="unavailable"):
        calendar_check.check_xnys_calendar(closes, opens, start="2024-03-08", end="2024-03-08")


@requires_calendar
def test_naive_and_duplicate_instants_rejected():
    closes, opens = _new_york_sessions(["2024-03-08", "2024-03-11"])
    with pytest.raises(ValueError, match="timezone-aware"):
        calendar_check.check_xnys_calendar(closes.tz_localize(None), opens, start="2024-03-08", end="2024-03-11")
    dup = pd.DatetimeIndex([closes[0], closes[0]])
    with pytest.raises(ValueError, match="unique"):
        calendar_check.check_xnys_calendar(dup, opens.set_axis(dup), start="2024-03-08", end="2024-03-11")
    opens = opens.astype(object)
    opens.iloc[0] = opens.iloc[0].tz_localize(None)
    with pytest.raises(ValueError, match="timezone-aware"):
        calendar_check.check_xnys_calendar(closes, opens, start="2024-03-08", end="2024-03-11")


@requires_calendar
def test_equivalent_utc_instants_have_identical_receipt():
    closes, opens = _new_york_sessions(["2024-03-08", "2024-03-11"])
    a = calendar_check.check_xnys_calendar(closes, opens, start="2024-03-08", end="2024-03-11")
    utc_closes = closes.tz_convert("UTC")
    utc_opens = opens.dt.tz_convert("UTC").set_axis(utc_closes)
    b = calendar_check.check_xnys_calendar(utc_closes, utc_opens, start="2024-03-08", end="2024-03-11")
    assert a["schedule_sha256"] == b["schedule_sha256"]


def test_explicit_valid_window_is_required():
    closes, opens = _new_york_sessions(["2024-03-08"])
    for start, end in [("2024/03/08", "2024-03-08"), ("2024-03-09", "2024-03-08"), ("2024-02-30", "2024-03-08")]:
        with pytest.raises(ValueError):
            calendar_check.check_xnys_calendar(closes, opens, start=start, end=end)


@requires_calendar
def test_wrong_dependency_version_fails_closed(monkeypatch):
    closes, opens = _new_york_sessions(["2024-03-08"])
    monkeypatch.setattr(calendar_check.importlib.metadata, "version", lambda name: "0.0.0")
    with pytest.raises(RuntimeError, match="4.13.2 required"):
        calendar_check.check_xnys_calendar(closes, opens, start="2024-03-08", end="2024-03-08")
