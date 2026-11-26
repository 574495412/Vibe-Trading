"""Exact non-earnings category, original identity, source and timing guards."""

from copy import deepcopy

import exchange_calendars as xcals
import pandas as pd
import pytest

from backtest.loaders.sec_material_agreements import build_agreement_corpus, agreement_response_windows, agreement_source_coverage


def table(rows):
    return {key: [row[key] for row in rows] for key in ["form", "filingDate", "acceptanceDateTime", "accessionNumber", "primaryDocument", "items"]}


def row(number=1, items="1.01,9.01", form="8-K", filed="2023-03-01", accepted="2023-03-01T21:00:00Z"):
    return dict(form=form, filingDate=filed, acceptanceDateTime=accepted,
                accessionNumber=f"0000000001-23-{number:06d}", primaryDocument="report.htm", items=items)


def corpus(rows, *, files=None, archives=None):
    return build_agreement_corpus(dict(cik=1, filings=dict(recent=table(rows), files=files or [])), archives or {},
                                   cik="0000000001", coverage_start="2022-01-01", coverage_end="2023-12-31")


def clocks():
    calendar = xcals.get_calendar("XNYS", start="2022-01-01", end="2023-05-01")
    closes = calendar.schedule.close
    decisions = closes.reindex(pd.to_datetime(["2023-03-31", "2023-04-28"])) + pd.Timedelta(minutes=5)
    return closes, decisions


def test_original_exact_item_excludes_coearnings_and_amendments():
    out = corpus([row(), row(2, items="1.01,2.02,9.01"), row(3, form="8-K/A"), row(4, items="8.01,9.01")])
    assert len(out["events"]) == 1 and out["events"][0]["status"] == "known"
    assert out["events"][0]["available_at"] == "2023-03-02T06:00:00+00:00"
    assert out["excluded_coearnings_rows"] == out["excluded_8ka_rows"] == 1


@pytest.mark.parametrize("items", ["", "1.010,9.01", "1.01,1.01"])
def test_absent_malformed_or_duplicate_item_metadata_unknown(items):
    out = corpus([row(items=items)])
    assert out["events"][0]["status"] == "unknown_item_classification"
    _, decisions = clocks()
    assert not agreement_source_coverage(out, decisions).source_coverage_known.any()


def test_unknown_clock_not_resurrected_and_future_unknown_does_not_block():
    out = corpus([row(accepted=""), row(2, filed="2023-04-10", accepted="")])
    closes, decisions = clocks()
    assert not agreement_response_windows(out, closes, decisions)["windows"]
    check = agreement_source_coverage(out, decisions).iloc[0]
    assert check.unknown_source_accessions == ["0000000001-23-000001"]


def test_accession_conflict_with_excluded_version_is_unknown():
    out = corpus([row(), row(items="2.02,9.01")])
    assert out["events"] and all(e["status"] == "conflicting_accession_versions" for e in out["events"])
    closes, decisions = clocks()
    assert not agreement_response_windows(out, closes, decisions)["windows"]


def test_incomplete_referenced_archive_blocks_source_coverage():
    name = "CIK0000000001-submissions-001.json"
    out = corpus([row()], files=[dict(name=name, filingFrom="2022-01-01", filingTo="2022-12-31", filingCount=1)])
    _, decisions = clocks()
    check = agreement_source_coverage(out, decisions).iloc[0]
    assert not check.source_coverage_known and check.bad_source_chunks == [name]


def test_identical_price_window_counted_once_and_completion_is_actual_close():
    out = corpus([row(), row(2)])
    closes, decisions = clocks()
    result = agreement_response_windows(out, closes, decisions)
    assert result["original_windows"] == 2 and result["merged_duplicate_price_windows"] == 1
    window = result["windows"][0]
    assert window["sessions"] == ["2023-03-02", "2023-03-03", "2023-03-06", "2023-03-07"]
    assert window["completion_at"] == "2023-03-07T21:00:00+00:00"
    assert len(window["source_accessions"]) == 2


def test_conflicting_source_bound_covers_observed_out_of_range_dates():
    name = "CIK0000000001-submissions-001.json"
    out = corpus([row()], files=[dict(name=name, filingFrom="2022-01-01", filingTo="2022-01-03", filingCount=1)],
                 archives={name: table([row(2)])})
    assert out["chunks"][0]["status"] == "metadata_date_conflict"
    assert out["chunks"][0]["end"] == "2023-03-01"
    _, decisions = clocks()
    assert not agreement_source_coverage(out, decisions).source_coverage_known.any()


def test_source_identity_and_parallel_columns_rejected():
    source = dict(cik=2, filings=dict(recent=table([row()]), files=[]))
    with pytest.raises(ValueError, match="issuer"):
        build_agreement_corpus(source, {}, cik="0000000001", coverage_start="2022-01-01", coverage_end="2023-12-31")
    source["cik"] = 1
    source["filings"]["recent"]["items"] = []
    with pytest.raises(ValueError):
        build_agreement_corpus(source, {}, cik="0000000001", coverage_start="2022-01-01", coverage_end="2023-12-31")
