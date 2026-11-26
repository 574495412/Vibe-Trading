"""Source admission of successive original earnings-category disclosures.

This supplies a predecessor identity, never sentiment or account returns. An
Item 2.02 event is not certified as a quarterly earnings release. Ambiguous
category/acceptance metadata between two events prevents a claimed sequence.
"""
from datetime import date
import re

import pandas as pd

from backtest.loaders.historical_events import _utc
from backtest.loaders.sec_material_agreements import _items
from backtest.loaders.sec_nt_filings import _columns, build_nt_corpus


def build_earnings_sequence(submissions, archives, *, cik, coverage_start, coverage_end):
    """Reuse native archive validation; preserve potential intervening unknowns."""
    native = build_nt_corpus(submissions, archives, cik=cik,
                            coverage_start=coverage_start, coverage_end=coverage_end)
    tables = [("recent", submissions["filings"]["recent"]), *sorted(archives.items())]
    groups = {}
    for _, table in tables:
        size = _columns(table)
        if not isinstance(table.get("items"), list) or len(table["items"]) != size:
            raise ValueError("Explicit parallel item metadata required")
        for i, accession in enumerate(table["accessionNumber"]):
            groups.setdefault(accession, set()).add(tuple(table[k][i] for k in (
                "form", "filingDate", "acceptanceDateTime", "primaryDocument", "items")))
    events = []
    for accession, versions in sorted(groups.items()):
        for form, filed, accepted, document, items_raw in sorted(versions, key=repr):
            if form != "8-K" or not coverage_start <= filed <= coverage_end:
                continue
            items = _items(items_raw)
            if items is not None and "2.02" not in items:
                continue
            clock, known = None, None
            status = "known"
            try:
                clock = _utc([accepted], "acceptance")[0]
                known = clock + pd.Timedelta(hours=1)
                if clock.tz_convert("America/New_York").date() != date.fromisoformat(filed):
                    status = "acceptance_date_conflict"
            except (ValueError, TypeError):
                status = "unknown_acceptance"
            if items is None:
                status = "unknown_item_classification"
            if len(versions) != 1:
                status = "conflicting_original_metadata"
            if not isinstance(document, str) or not document:
                status = "unknown_primary_document"
            events.append(dict(cik=cik, accession=accession, filing_date=filed,
                               accepted_at=clock.isoformat() if clock is not None else None,
                               known_at=known.isoformat() if known is not None else None,
                               status=status, items=items_raw, document=document))
    chunks = []
    for chunk in native["chunks"]:
        item = dict(chunk)
        table = archives.get(item["name"])
        if table is not None and table["filingDate"]:
            item["start"] = min(item["start"], min(table["filingDate"]))
            item["end"] = max(item["end"], max(table["filingDate"]))
        chunks.append(item)
    return dict(cik=cik, coverage_start=coverage_start, coverage_end=coverage_end,
                source_rows=native["source_rows"], chunks=chunks, events=events,
                quarterly_identity_certified=False, historical_first_seen_certified=False)


def admit_earnings_predecessor(corpus, current, *, captured_keys):
    """Require the immediate observed predecessor, never skip a missing exhibit.

    ``current`` is the original selected event from the frozen text manifest.
    ``captured_keys`` describes the preselected corpus, not successful sentiment:
    both actual source admissions remain separately required before subtraction.
    """
    if not re.fullmatch(r"\d{10}", str(current["cik"])) or current["cik"] != corpus["cik"]:
        raise ValueError("Exact current issuer identity required")
    now = pd.Timestamp(current["known_at"])
    if now.tzinfo is None:
        raise ValueError("Aware current availability clock required")
    unknown = dict(status="unknown", predecessor=None, reason=None,
                   quarterly_identity_certified=False, historical_first_seen_certified=False)
    current_rows = [e for e in corpus["events"] if e["accession"] == current["accession"]]
    if len(current_rows) != 1 or current_rows[0]["status"] != "known":
        return dict(unknown, reason="current_source_metadata_unknown")
    event = current_rows[0]
    if pd.Timestamp(event["known_at"]) != now:
        return dict(unknown, reason="current_availability_mismatch")
    candidates = [e for e in corpus["events"] if e["status"] == "known"
                  and pd.Timestamp(e["known_at"]) < now]
    if not candidates:
        return dict(unknown, reason="no_observed_predecessor")
    latest = max(pd.Timestamp(e["known_at"]) for e in candidates)
    previous = [e for e in candidates if pd.Timestamp(e["known_at"]) == latest]
    if len(previous) != 1:
        return dict(unknown, reason="predecessor_clock_tie")
    previous = previous[0]
    # Other current-clock candidates cannot establish an ordered event sequence.
    if any(e["accession"] != event["accession"] and e["known_at"] is not None
           and pd.Timestamp(e["known_at"]) == now for e in corpus["events"]):
        return dict(unknown, reason="current_clock_tie")
    lo, hi = previous["filing_date"], event["filing_date"]
    if hi < lo:
        return dict(unknown, reason="filing_order_conflict")
    if any(c["status"] != "complete" and c["start"] <= hi and c["end"] >= lo
           for c in corpus["chunks"]):
        return dict(unknown, reason="source_coverage_unknown")
    if any(e["status"] != "known" and lo <= e["filing_date"] <= hi for e in corpus["events"]):
        return dict(unknown, reason="intervening_source_unknown")
    key = corpus["cik"] + "__" + previous["accession"]
    if key not in captured_keys:
        return dict(unknown, reason="immediate_predecessor_not_in_frozen_text_corpus")
    return dict(unknown, status="paired", reason=None, predecessor=previous,
                elapsed_calendar_days=(now-latest).total_seconds()/86400)
