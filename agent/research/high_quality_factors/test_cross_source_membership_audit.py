"""Synthetic checks for the source-comparison semantics; no market outcomes."""

import pandas as pd
import pytest

from research.high_quality_factors.cross_source_membership_audit import compare


def _inputs():
    law = pd.DataFrame([
        ("A", "1", "2010-01-01", "2016-01-01", "2010-01-01"),
        ("BRK.B", "2", "2010-01-01", "", "2010-01-01"),
        ("WAIT", "3", "2010-01-01", "", "2016-01-01"),
        ("APPROX", "4", "2015-01-01*", "", "2015-01-01"),
        ("GONE", "5", "2010-01-01", "2015-12-31", "2010-01-01"),
    ], columns=["symbol", "cik", "date_added", "date_removed", "created_at"])
    john = pd.DataFrame([
        ("A", "2010-01-01", None), ("BRK-B", "2010-01-01", None),
        ("APPROX", "2015-01-01", None), ("X-200901", "2010-01-01", None),
        ("GONE", "2010-01-01", "2015-12-31"),
    ], columns=["ticker", "start", "end"])
    return law, john


def test_half_open_intervals_revision_date_and_separate_alias_diagnostic():
    law, john = _inputs()
    row = compare(law, john, dates=["2015-12-31"])["snapshots"][0]
    assert row["johnbrick_rows"] == 4 and row["lawcal_rows"] == 3
    assert row["lawcal_effective_but_created_later"] == 1
    assert row["lawcal_active_approx_added_or_removed"] == 1
    assert row["exact_match_count"] == 2 and row["normalized_dot_dash_match_count"] == 3
    assert row["johnbrick_only_exact"] == ["BRK-B", "X-200901"]
    assert row["lawcal_only_exact"] == ["BRK.B"]
    assert row["johnbrick_only_normalized"] == ["X-200901"]


def test_ambiguity_is_reported_without_selecting_an_identity():
    law, john = _inputs()
    extra = pd.DataFrame([("BRK-B", "9", "2010-01-01", "", "2010-01-01")], columns=law.columns)
    law = pd.concat([law, extra, extra], ignore_index=True)
    row = compare(law, john, dates=["2015-12-31"])["snapshots"][0]
    assert row["lawcal_duplicate_active_symbols"] == ["BRK-B"]
    assert row["lawcal_dot_dash_collisions"] == ["BRK-B"]
    assert row["lawcal_rows"] > row["lawcal_unique_symbols"]


def test_malformed_and_out_of_scope_dates_fail_closed():
    law, john = _inputs()
    with pytest.raises(ValueError, match="outside lawcal"):
        compare(law, john, dates=["2005-12-30"])
    law.loc[0, "date_added"] = "unverified"
    with pytest.raises(ValueError, match="date token"):
        compare(law, john, dates=["2015-12-31"])
