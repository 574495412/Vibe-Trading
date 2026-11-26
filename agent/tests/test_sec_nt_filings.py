from copy import deepcopy

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.sec_nt_filings import build_nt_corpus, nt_filing_snapshots
from src.factors.zoo.core.neg_nt_notification_presence import compute

CIK = "0000000001"
NAME = "CIK" + CIK + "-submissions-001.json"


def table(form="10-K", day="2023-04-03", acc="0000000001-23-000001"):
    return dict(
        form=[form],
        filingDate=[day],
        accessionNumber=[acc],
        acceptanceDateTime=[day + "T18:00:00Z"],
        primaryDocument=["filing.htm"],
    )


def source(recent=None, meta=None):
    return dict(cik=1, filings=dict(recent=recent or table(), files=meta or []))


def corpus(sub=None, archives=None):
    return build_nt_corpus(
        sub or source(), archives or {}, cik=CIK, coverage_start="2022-01-01", coverage_end="2024-12-31"
    )


@pytest.fixture
def sessions():
    return xcals.get_calendar("XNYS", start="2022-01-03", end="2024-12-31").sessions


def decisions(day="2023-05-31"):
    calendar = xcals.get_calendar("XNYS")
    return pd.DataFrame(
        [dict(decision=day, decision_at=calendar.session_close(pd.Timestamp(day)) + pd.Timedelta(minutes=5))]
    )


def test_nt_positive_and_complete_zero_and_amendment_not_new_event(sessions):
    assert nt_filing_snapshots(corpus(), decisions(), sessions).nt_presence.iloc[0] == 0
    original = corpus(source(table("NT 10-Q")))
    assert nt_filing_snapshots(original, decisions(), sessions).nt_presence.iloc[0] == 1
    amended = corpus(source(table("NT 10-Q/A")))
    assert not amended["events"] and amended["amendment_rows_not_new_events"] == 1
    assert nt_filing_snapshots(amended, decisions(), sessions).nt_presence.iloc[0] == 0


def test_exact_session_age_endpoints_and_early_close(sessions):
    c = corpus(source(table("NT 10-K")))
    position = sessions.get_loc(pd.Timestamp("2023-04-03"))
    days = [sessions[position + n].strftime("%Y-%m-%d") for n in [2, 3, 182, 183]]
    observed = [nt_filing_snapshots(c, decisions(day), sessions).nt_presence.iloc[0] for day in days]
    assert observed == [0, 1, 1, 0]
    assert nt_filing_snapshots(c, decisions("2023-07-03"), sessions).nt_presence.iloc[0] == 1
    early = decisions()
    early.loc[0, "decision_at"] = pd.Timestamp("2023-05-31T18:00Z")
    with pytest.raises(ValueError):
        nt_filing_snapshots(c, early, sessions)


def test_missing_and_conflicting_archives_never_make_zero(sessions):
    meta = [dict(name=NAME, filingCount=1, filingFrom="2022-06-01", filingTo="2023-04-03")]
    missing = corpus(source(meta=meta))
    x = nt_filing_snapshots(missing, decisions(), sessions)
    assert pd.isna(x.nt_presence.iloc[0]) and not x.coverage_complete.iloc[0]
    bad = corpus(source(meta=meta), {NAME: table(day="2023-04-04")})
    assert bad["chunks"][0]["status"] == "metadata_date_conflict"
    assert pd.isna(nt_filing_snapshots(bad, decisions(), sessions).nt_presence.iloc[0])
    # One observed positive can prove binary presence even when absence is unproved.
    positive = corpus(source(table("NT 10-Q"), meta), {})
    row = nt_filing_snapshots(positive, decisions(), sessions).iloc[0]
    assert row.nt_presence == 1 and not row.coverage_complete


def test_unknown_acceptance_and_conflicting_accessions_are_unknown(sessions):
    t = table("NT 10-Q")
    t["acceptanceDateTime"] = [None]
    row = nt_filing_snapshots(corpus(source(t)), decisions(), sessions).iloc[0]
    assert pd.isna(row.nt_presence) and row.observed_unknown_events == 1
    meta = [dict(name=NAME, filingCount=1, filingFrom="2023-04-03", filingTo="2023-04-03")]
    x = corpus(source(table("NT 10-Q"), meta), {NAME: table("10-Q")})
    assert x["events"][0]["status"] == "conflicting_accession_versions"
    assert pd.isna(nt_filing_snapshots(x, decisions(), sessions).nt_presence.iloc[0])


@pytest.mark.parametrize(
    "kind", ["cik", "accession", "parallel", "date", "archive_name", "duplicate_meta", "extra_archive"]
)
def test_invalid_source_schema_rejects(kind):
    x = source()
    a = {}
    if kind == "cik":
        x["cik"] = 2
    elif kind == "accession":
        x["filings"]["recent"]["accessionNumber"] = ["bad"]
    elif kind == "parallel":
        x["filings"]["recent"]["form"] = []
    elif kind == "date":
        x["filings"]["recent"]["filingDate"] = ["2023-02-30"]
    elif kind in {"archive_name", "duplicate_meta"}:
        m = dict(name=NAME, filingCount=1, filingFrom="2023-01-01", filingTo="2023-04-03")
        if kind == "archive_name":
            m["name"] = "CIK0000000002-submissions-001.json"
        x["filings"]["files"] = [m, m] if kind == "duplicate_meta" else [m]
    elif kind == "extra_archive":
        a = {NAME: table()}
    with pytest.raises(ValueError):
        corpus(x, a)


def test_future_events_and_input_mutation_prefix_invariance(sessions):
    c = corpus(source(table("NT 10-Q")))
    original = deepcopy(c)
    prefix = nt_filing_snapshots(c, decisions(), sessions)
    future = deepcopy(c["events"][0])
    future.update(filing_date="2024-04-03", available_at="2024-04-04T05:00Z", fallback_known_at="2024-04-04T05:00Z")
    expanded = deepcopy(c)
    expanded["events"].append(future)
    pd.testing.assert_frame_equal(prefix, nt_filing_snapshots(expanded, decisions(), sessions), check_exact=True)
    assert c == original
    broken = sessions.delete(10)
    with pytest.raises(ValueError):
        nt_filing_snapshots(c, decisions(), broken)


def test_registry_indicator_validity_and_bool_sign():
    x = pd.DataFrame({"A": [0.0, 1.0, np.nan, 2.0, -1.0]})
    actual = compute({"nt_notification_presence": x})
    assert actual.A.iloc[:2].tolist() == [0.0, -1.0] and actual.A.iloc[2:].isna().all()
    assert compute({"nt_notification_presence": pd.DataFrame({"A": [True, False]})}).A.tolist() == [-1.0, 0.0]
