"""Local input admission of original non-earnings 8-K Item1.01 disclosures.

Metadata identifies disclosure categories, not positive contracts or economic
terms. This module supplies clocks/windows/coverage, never account returns.
"""

from datetime import date
import re

import pandas as pd

from backtest.loaders.filing_windows import admitted_filing_windows
from backtest.loaders.historical_events import _utc
from backtest.loaders.sec_nt_filings import _columns


def _items(raw):
    if not isinstance(raw, str) or not raw:
        return None
    tokens = raw.split(",")
    if len(set(tokens)) != len(tokens) or any(not re.fullmatch(r"\d\.\d{2}", v) for v in tokens):
        return None
    return set(tokens)


def build_agreement_corpus(submissions, archives, *, cik, coverage_start, coverage_end):
    """Preserve original rows, source-bound conflicts and unclassifiable8Ks."""
    if not re.fullmatch(r"\d{10}", cik) or str(submissions.get("cik", "")).zfill(10) != cik:
        raise ValueError("Exact source issuer CIK required")
    begin, end = date.fromisoformat(coverage_start), date.fromisoformat(coverage_end)
    if end < begin:
        raise ValueError("Ordered source bounds required")
    recent = submissions["filings"]["recent"]
    sources, chunks, expected = [("recent", recent)], [], set()
    for meta in submissions["filings"].get("files", []):
        name = meta["name"]
        if not re.fullmatch("CIK" + cik + r"-submissions-\d{3}\.json", name):
            raise ValueError("Historical reference issuer mismatch")
        lo, hi = date.fromisoformat(meta["filingFrom"]), date.fromisoformat(meta["filingTo"])
        if hi < lo or type(meta["filingCount"]) is not int or meta["filingCount"] < 1:
            raise ValueError("Valid source range and count required")
        if hi < begin or lo > end:
            continue
        if name in expected:
            raise ValueError("Duplicate source reference")
        expected.add(name)
        table = archives.get(name)
        status = "missing_archive"
        support_start, support_end = meta["filingFrom"], meta["filingTo"]
        if table is not None:
            size = _columns(table)
            status = "complete"
            if size != meta["filingCount"]:
                status = "metadata_count_conflict"
            elif size and (min(table["filingDate"]) < meta["filingFrom"] or max(table["filingDate"]) > meta["filingTo"]):
                status = "metadata_date_conflict"
            if size:
                # A conflicting out-of-range row is uncertain also in its
                # observed period, not merely the incorrectly declared range.
                support_start = min(support_start, min(table["filingDate"]))
                support_end = max(support_end, max(table["filingDate"]))
            sources.append((name, table))
        chunks.append(dict(name=name, start=support_start, end=support_end,
                           declared_start=meta["filingFrom"], declared_end=meta["filingTo"], status=status))
    if set(archives) - expected:
        raise ValueError("Undeclared historical payload")
    groups, source_rows, amendments = {}, 0, 0
    for _, table in sources:
        source_rows += _columns(table)
        if not isinstance(table.get("items"), list) or len(table["items"]) != len(table["form"]):
            raise ValueError("Parallel explicit item metadata required")
        for i, acc in enumerate(table["accessionNumber"]):
            form, filed = table["form"][i], table["filingDate"][i]
            amendments += form == "8-K/A" and coverage_start <= filed <= coverage_end
            # Keep all forms for conflict detection at an original accession.
            row = tuple(table[key][i] for key in ["form", "filingDate", "acceptanceDateTime", "primaryDocument", "items"])
            groups.setdefault(acc, set()).add(row)
    events, coearnings = [], 0
    for accession, versions in sorted(groups.items()):
        relevant = [v for v in versions if v[0] == "8-K" and coverage_start <= v[1] <= coverage_end]
        for form, filed, accepted, document, raw_items in relevant:
            items = _items(raw_items)
            if items is not None and "2.02" in items:
                coearnings += "1.01" in items
            potential = items is None or ("1.01" in items and "2.02" not in items)
            # A conflicting excluded version must not erase a candidate.
            potential |= len(versions) != 1 and any(_items(v[4]) is None or "1.01" in (_items(v[4]) or set()) for v in relevant)
            if not potential:
                continue
            fallback = (pd.Timestamp(filed) + pd.Timedelta(days=1, hours=1)).tz_localize("America/New_York").tz_convert("UTC")
            known, status = fallback, "known"
            try:
                clock = _utc([accepted], "acceptance")[0]
                known = max(fallback, clock + pd.Timedelta(hours=1))
                if clock.tz_convert("America/New_York").date() != date.fromisoformat(filed):
                    status = "acceptance_date_conflict"
            except (ValueError, TypeError):
                status = "unknown_acceptance"
            if items is None:
                status = "unknown_item_classification"
            if not isinstance(document, str) or not document:
                status = "unknown_primary_document"
            if len(versions) != 1:
                status = "conflicting_accession_versions"
            events.append(dict(cik=cik, accession=accession, form=form, filing_date=filed, items=raw_items,
                               accepted_source=accepted, document=document, available_at=known.isoformat(),
                               fallback_known_at=fallback.isoformat(), status=status))
    return dict(cik=cik, coverage_start=coverage_start, coverage_end=coverage_end,
                source_recent_nonempty=bool(recent["form"]), chunks=chunks, events=events,
                source_rows=source_rows, excluded_8ka_rows=amendments, excluded_coearnings_rows=coearnings)


def agreement_response_windows(corpus, session_closes, decision_closes):
    """Use the existing native four-close owner; merge equal price evidence once."""
    records, sources = [], {}
    for event in corpus["events"]:
        if event["status"] != "known":
            continue
        identity = str(int(event["accession"].replace("-", "")))
        if identity in sources:
            raise ValueError("Duplicate original publication")
        sources[identity] = event
        records.append(dict(stock_code=corpus["cik"], news_id=identity, language="en", release_utc=event["available_at"]))
    admitted = admitted_filing_windows(records, session_closes=session_closes, decision_clocks=decision_closes,
                                       reaction_closes=4, lag=pd.Timedelta(0), max_age=pd.Timedelta(days=365))
    groups = {}
    for window in admitted["windows"]:
        groups.setdefault(tuple(window["sessions"]), []).append(window)
    windows = []
    for span, rows in sorted(groups.items()):
        first = min(rows, key=lambda row: (pd.Timestamp(row["available_at"]), int(row["news_id"])))
        windows.append(dict(sessions=list(span), available_at=first["available_at"],
                            completion_at=first["window_close_utc"], novelty=1.0,
                            source_accessions=sorted(sources[row["news_id"]]["accession"] for row in rows)))
    return dict(windows=windows, original_windows=len(admitted["windows"]),
                merged_duplicate_price_windows=len(admitted["windows"])-len(windows),
                unfinished_in_supplied_calendar=admitted["skipped"],
                owner="backtest.loaders.filing_windows.admitted_filing_windows")


def agreement_source_coverage(corpus, decision_closes):
    """Do not manufacture a complete history from incomplete category/clock data."""
    rows = []
    for day, cutoff in decision_closes.items():
        if pd.Timestamp(cutoff).tzinfo is None:
            raise ValueError("Timezone-aware decision required")
        lower = cutoff - pd.Timedelta(days=365)
        source_lower = (lower.tz_convert("America/New_York").date() - pd.Timedelta(days=7)).isoformat()
        source_upper = cutoff.tz_convert("America/New_York").date().isoformat()
        bad = [r["name"] for r in corpus["chunks"] if r["status"] != "complete" and r["start"] <= source_upper and r["end"] >= source_lower]
        uncertain = [r["accession"] for r in corpus["events"] if r["status"] != "known"
                     and lower - pd.Timedelta(days=7) <= pd.Timestamp(r["fallback_known_at"]) <= cutoff]
        known = corpus["source_recent_nonempty"] and corpus["coverage_start"] <= source_lower and corpus["coverage_end"] >= source_upper and not bad and not uncertain
        rows.append(dict(decision=str(day.date()), source_coverage_known=bool(known),
                         bad_source_chunks=bad, unknown_source_accessions=uncertain))
    return pd.DataFrame(rows)
