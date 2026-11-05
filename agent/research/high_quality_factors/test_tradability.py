"""Execution-status timing and missing-data tests use synthetic inputs only."""

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.tradability import opens_as_known_at_session


def fixture():
    labels = pd.DatetimeIndex(["2023-03-09 16:00", "2023-03-10 16:00", "2023-03-13 16:00"],
                              tz="America/New_York")
    opens_at = pd.Series(labels.normalize() + pd.Timedelta(hours=9, minutes=30), index=labels)
    names = ["SIVB", "OTHER"]
    opens = pd.DataFrame([[100., 50.], [100., 50.], [100., 50.]], index=labels, columns=names)
    status = pd.DataFrame("allowed", index=labels, columns=names)
    known = pd.DataFrame({name: opens_at - pd.Timedelta(minutes=1) for name in names}, index=labels)
    return labels, opens_at, opens, status, known


def test_synthetic_preopen_block_and_late_block_are_distinct():
    dates, opens_at, opens, status, known = fixture()
    status.loc[dates[1], "SIVB"] = "blocked"
    known.loc[dates[1], "SIVB"] = pd.Timestamp("2023-03-10 08:35:18", tz=dates.tz)
    before_open = opens_as_known_at_session(opens, status, known, opens_at)
    assert before_open.reason.loc[dates[1], "SIVB"] == "blocked"
    assert not before_open.can_execute.loc[dates[1], "SIVB"]
    assert pd.isna(before_open.masked_open.loc[dates[1], "SIVB"])
    # The timestamp above is a synthetic availability assumption; an actual
    # halt event time alone does not establish when data became available.
    known.loc[dates[1], "SIVB"] = pd.Timestamp("2023-03-10 09:30:01", tz=dates.tz)
    late = opens_as_known_at_session(opens, status, known, opens_at)
    assert late.reason.loc[dates[1], "SIVB"] == "known_after_open"
    assert pd.isna(late.masked_open.loc[dates[1], "SIVB"])
    assert late.masked_open.loc[dates[1], "OTHER"] == 50.


@pytest.mark.parametrize("bad", [0., -1., np.nan, np.inf, -np.inf])
def test_invalid_open_never_passes_even_when_explicitly_allowed(bad):
    dates, opens_at, opens, status, known = fixture()
    opens.loc[dates[1], "SIVB"] = bad
    result = opens_as_known_at_session(opens, status, known, opens_at)
    assert result.reason.loc[dates[1], "SIVB"] == "invalid_open"
    assert pd.isna(result.masked_open.loc[dates[1], "SIVB"])


def test_unknown_missing_timestamp_and_boundary_time():
    dates, opens_at, opens, status, known = fixture()
    status.loc[dates[0], "SIVB"] = "unknown"
    status.loc[dates[0], "OTHER"] = pd.NA
    known.loc[dates[1], "SIVB"] = pd.NaT
    known.loc[dates[2], "SIVB"] = opens_at.loc[dates[2]]
    result = opens_as_known_at_session(opens, status, known, opens_at)
    assert result.reason.loc[dates[0]].tolist() == ["status_unknown", "status_unknown"]
    assert result.reason.loc[dates[1], "SIVB"] == "known_at_missing"
    assert result.reason.loc[dates[2], "SIVB"] == "allowed"
    assert result.can_execute.loc[dates[2], "SIVB"]


def test_later_status_changes_do_not_modify_prior_view():
    dates, opens_at, opens, status, known = fixture()
    baseline = opens_as_known_at_session(opens, status, known, opens_at)
    status.loc[dates[1]:, "SIVB"] = "blocked"
    known.loc[dates[1]:, "SIVB"] = pd.NaT
    opens.loc[dates[1]:, "SIVB"] = np.nan
    updated = opens_as_known_at_session(opens, status, known, opens_at)
    pd.testing.assert_frame_equal(updated.masked_open.iloc[:1], baseline.masked_open.iloc[:1])
    pd.testing.assert_frame_equal(updated.can_execute.iloc[:1], baseline.can_execute.iloc[:1])
    pd.testing.assert_frame_equal(updated.reason.iloc[:1], baseline.reason.iloc[:1])


def test_alignment_and_timezone_errors_fail_closed():
    dates, opens_at, opens, status, known = fixture()
    with pytest.raises(ValueError, match="exactly aligned"):
        opens_as_known_at_session(opens, status.iloc[::-1], known, opens_at)
    with pytest.raises(ValueError, match="align exactly"):
        opens_as_known_at_session(opens, status, known, opens_at.iloc[::-1])
    status.iloc[0, 0] = "yes"
    with pytest.raises(ValueError, match="status values"):
        opens_as_known_at_session(opens, status, known, opens_at)
    status.iloc[0, 0] = "allowed"
    known = known.astype(object)
    known.iloc[0, 0] = pd.Timestamp("2023-03-09 08:00")
    with pytest.raises(ValueError, match="timezone-aware"):
        opens_as_known_at_session(opens, status, known, opens_at)
    opens_at.iloc[0] = opens_at.iloc[0] - pd.Timedelta(days=1)
    with pytest.raises(ValueError, match="same New York date"):
        opens_as_known_at_session(opens, status, known, opens_at)


@pytest.mark.parametrize("kind", ["bool_column", "mixed_bool", "numeric_string", "complex"])
def test_boolean_string_and_complex_prices_fail_closed(kind):
    _, opens_at, opens, status, known = fixture()
    if kind == "bool_column":
        opens["SIVB"] = True
    elif kind == "mixed_bool":
        opens = opens.astype(object)
        opens.iloc[0, 0] = True
    elif kind == "numeric_string":
        opens = opens.astype(object)
        opens.iloc[0, 0] = "100"
    else:
        opens = opens.astype(complex)
    with pytest.raises(ValueError, match="real numeric, non-boolean"):
        opens_as_known_at_session(opens, status, known, opens_at)
