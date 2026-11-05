import pandas as pd
import pytest

from research.high_quality_factors.sp500_calendar_audit import compare_dates


def test_reports_missing_extra_duplicate_and_invalid_prices():
    expected = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
    spy = pd.DataFrame({"date": pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-03", "2024-01-05"]),
                        "open": [1., 2., None, 1.], "close": [1., 2., 2., 0.]})
    result = compare_dates(spy, expected)
    assert result["missing_from_spy"] == ["2024-01-04"]
    assert result["outside_reference"] == ["2024-01-05"]
    assert result["duplicate_dates"] == ["2024-01-03"]
    assert result["nonpositive_or_missing_spy_open_or_close_rows"] == 2


def test_rejects_timezones_ambiguous_intraday_and_bad_reference():
    expected = pd.to_datetime(["2024-01-02", "2024-01-03"])
    spy = pd.DataFrame({"date": expected, "open": [1., 1.], "close": [1., 1.]})
    bad = spy.copy()
    bad.loc[0, "date"] += pd.Timedelta(hours=1)
    with pytest.raises(ValueError, match="normalized"):
        compare_dates(bad, expected)
    with pytest.raises(ValueError, match="timezone-naive"):
        compare_dates(spy, expected.tz_localize("UTC"))
    with pytest.raises(ValueError, match="unique"):
        compare_dates(spy, expected[[0, 0]])
