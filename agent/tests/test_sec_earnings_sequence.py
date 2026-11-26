"""Source ordering is independent of sentiment success and stock-return labels."""
from copy import deepcopy

import pytest

from backtest.loaders.sec_earnings_sequence import build_earnings_sequence, admit_earnings_predecessor


CIK = "0000000001"


def table(rows):
    keys = ["accessionNumber", "form", "filingDate", "acceptanceDateTime", "primaryDocument", "items"]
    return {k: [r[i] for r in rows] for i, k in enumerate(keys)}


def fixture():
    rows = [("0000000001-23-000001", "8-K", "2023-01-05", "2023-01-05T15:00:00Z", "a.htm", "2.02,9.01"),
            ("0000000001-23-000002", "8-K", "2023-04-05", "2023-04-05T15:00:00Z", "b.htm", "2.02,9.01")]
    source = {"cik": 1, "filings": {"recent": table(rows), "files": []}}
    current = dict(cik=CIK, accession=rows[1][0], known_at="2023-04-05T16:00:00Z")
    return source, current, {CIK + "__" + rows[0][0]}


def build(source, archives=None):
    return build_earnings_sequence(source, archives or {}, cik=CIK,
                                   coverage_start="2022-01-01", coverage_end="2023-12-31")


def test_immediate_predecessor_with_original_clock():
    source, current, keys = fixture()
    result = admit_earnings_predecessor(build(source), current, captured_keys=keys)
    assert result["status"] == "paired" and result["elapsed_calendar_days"] == 90
    assert result["predecessor"]["accession"].endswith("000001")
    assert not result["quarterly_identity_certified"]


def test_missing_immediate_source_never_skips_to_an_older_success():
    source, current, keys = fixture()
    t = source["filings"]["recent"]
    extra = table([("0000000001-23-000003", "8-K", "2023-03-01", "2023-03-01T15:00:00Z", "c.htm", "2.02")])
    for k in t: t[k] += extra[k]
    result = admit_earnings_predecessor(build(source), current, captured_keys=keys)
    assert result["reason"] == "immediate_predecessor_not_in_frozen_text_corpus"


@pytest.mark.parametrize("kind", ["category", "acceptance", "conflict"])
def test_intervening_unknown_blocks_claimed_sequence(kind):
    source, current, keys = fixture()
    t = source["filings"]["recent"]
    row = ("0000000001-23-000003", "8-K", "2023-03-01", "2023-03-01T15:00:00Z", "c.htm", "2.02")
    if kind == "category": row = (*row[:5], "")
    if kind == "acceptance": row = (*row[:3], "", *row[4:])
    extra = table([row])
    for k in t: t[k] += extra[k]
    if kind == "conflict":
        extra = table([(*row[:5], "1.01")])
        for k in t: t[k] += extra[k]
    result = admit_earnings_predecessor(build(source), current, captured_keys=keys)
    assert result["reason"] == "intervening_source_unknown"


def test_amendment_and_non_earnings_original_are_not_predecessors():
    source, current, keys = fixture()
    t = source["filings"]["recent"]
    for form, items in [("8-K/A", "2.02"), ("8-K", "1.01")]:
        extra = table([("0000000001-23-000003", form, "2023-03-01", "2023-03-01T15:00:00Z", "c.htm", items)])
        for k in t: t[k] += extra[k]
    assert admit_earnings_predecessor(build(source), current, captured_keys=keys)["status"] == "paired"


def test_missing_archive_keeps_sequence_unknown():
    source, current, keys = fixture()
    source["filings"]["files"] = [dict(name="CIK0000000001-submissions-001.json", filingFrom="2022-01-01", filingTo="2023-12-31", filingCount=1)]
    assert admit_earnings_predecessor(build(source), current, captured_keys=keys)["reason"] == "source_coverage_unknown"


def test_future_events_do_not_change_predecessor():
    source, current, keys = fixture()
    before = admit_earnings_predecessor(build(source), current, captured_keys=keys)
    extra = table([("0000000001-23-000004", "8-K", "2023-10-05", "2023-10-05T15:00:00Z", "future.htm", "2.02")])
    for k in source["filings"]["recent"]: source["filings"]["recent"][k] += extra[k]
    assert admit_earnings_predecessor(build(source), current, captured_keys=keys) == before


def test_clock_and_issuer_contracts():
    source, current, keys = fixture()
    corpus = build(source)
    bad = dict(current, known_at="2023-04-05T15:00:00Z")
    assert admit_earnings_predecessor(corpus, bad, captured_keys=keys)["reason"] == "current_availability_mismatch"
    with pytest.raises(ValueError, match="issuer"):
        admit_earnings_predecessor(corpus, dict(current, cik="0000000002"), captured_keys=keys)
    with pytest.raises(ValueError, match="Aware"):
        admit_earnings_predecessor(corpus, dict(current, known_at="2023-04-05"), captured_keys=keys)
