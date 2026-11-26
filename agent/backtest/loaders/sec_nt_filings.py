"""Issuer-specific original NT notifications from declared SEC index history.

An NT form is an observed notification, not proof of missed legal grace periods,
accounting causes or financial distress. Absence requires complete source support.
"""

from datetime import date
import re

import exchange_calendars as xcals
import pandas as pd

from backtest.loaders.historical_events import _utc

FORMS = {"NT 10-K", "NT 10-Q"}
REQUIRED = {"accessionNumber", "form", "filingDate", "acceptanceDateTime", "primaryDocument"}


def _columns(table):
    if not isinstance(table, dict) or not REQUIRED <= set(table):
        raise ValueError("Complete SEC filing-column contract required")
    size = len(table["form"])
    if any(not isinstance(table[k], list) for k in REQUIRED) or any(
        isinstance(v, list) and len(v) != size for v in table.values()
    ):
        raise ValueError("SEC parallel-column lengths disagree")
    for form, filed, accession in zip(table["form"], table["filingDate"], table["accessionNumber"], strict=True):
        if not isinstance(form, str) or not form or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", str(accession)):
            raise ValueError("Explicit form and original accession required")
        if date.fromisoformat(filed).isoformat() != filed:
            raise ValueError("Canonical filing date required")
    return size


def build_nt_corpus(submissions, archives, *, cik, coverage_start, coverage_end):
    """Validate a declared complete API reference set, preserving metadata conflicts."""
    if not re.fullmatch(r"\d{10}", cik) or str(submissions.get("cik", "")).zfill(10) != cik:
        raise ValueError("Exact source issuer CIK required")
    begin, end = date.fromisoformat(coverage_start), date.fromisoformat(coverage_end)
    if end < begin:
        raise ValueError("Ordered declared source bounds required")
    recent = submissions["filings"]["recent"]
    _columns(recent)
    sources = [("recent", recent)]
    chunks = []
    expected = set()
    for meta in submissions["filings"].get("files", []):
        name = meta["name"]
        if not re.fullmatch("CIK" + cik + r"-submissions-\d{3}\.json", name):
            raise ValueError("Historical source reference issuer mismatch")
        lo, hi = date.fromisoformat(meta["filingFrom"]), date.fromisoformat(meta["filingTo"])
        if (
            hi < lo
            or isinstance(meta["filingCount"], bool)
            or not isinstance(meta["filingCount"], int)
            or meta["filingCount"] < 1
        ):
            raise ValueError("Valid historical index metadata required")
        if hi < begin or lo > end:
            continue
        if name in expected:
            raise ValueError("Duplicate historical source reference")
        expected.add(name)
        table = archives.get(name)
        status = "missing_archive"
        if table is not None:
            size = _columns(table)
            status = "complete"
            if size != meta["filingCount"]:
                status = "metadata_count_conflict"
            elif size and (
                min(table["filingDate"]) < meta["filingFrom"] or max(table["filingDate"]) > meta["filingTo"]
            ):
                status = "metadata_date_conflict"
            sources.append((name, table))
        chunks.append(dict(name=name, start=meta["filingFrom"], end=meta["filingTo"], status=status))
    if set(archives) - expected:
        raise ValueError("Undeclared or out-of-scope historical payload")
    # Find candidate accessions first, then check every occurrence of those
    # accessions, including a conflicting non-NT version elsewhere in the corpus.
    candidates = {
        acc
        for _, table in sources
        for acc, form in zip(table["accessionNumber"], table["form"], strict=True)
        if form in FORMS
    }
    groups = {acc: set() for acc in candidates}
    amendments = 0
    source_rows = 0
    for _, table in sources:
        source_rows += len(table["form"])
        for i, acc in enumerate(table["accessionNumber"]):
            if table["form"][i] in {"NT 10-K/A", "NT 10-Q/A"}:
                amendments += 1
            if acc in candidates:
                groups[acc].add(
                    tuple(table[key][i] for key in ["form", "filingDate", "acceptanceDateTime", "primaryDocument"])
                )
    events = []
    for accession, versions in sorted(groups.items()):
        for form, filed, accepted, document in sorted(versions, key=repr):
            if form not in FORMS:
                continue
            fallback = (pd.Timestamp(filed) + pd.Timedelta(hours=23, minutes=59, seconds=59)).tz_localize(
                "America/New_York"
            ).tz_convert("UTC") + pd.Timedelta(hours=1)
            known = fallback
            status = "known"
            try:
                accepted_at = _utc([accepted], "acceptance")[0]
                known = max(fallback, accepted_at + pd.Timedelta(hours=1))
                # Acceptance must agree with the declared filing date in NY.
                if accepted_at.tz_convert("America/New_York").date() != date.fromisoformat(filed):
                    status = "acceptance_date_conflict"
            except (ValueError, TypeError):
                status = "unknown_acceptance"
            if len(versions) != 1:
                status = "conflicting_accession_versions"
            events.append(
                dict(
                    cik=cik,
                    accession=accession,
                    form=form,
                    filing_date=filed,
                    accepted_source=accepted,
                    document=document,
                    available_at=known.isoformat(),
                    fallback_known_at=fallback.isoformat(),
                    status=status,
                )
            )
    return dict(
        cik=cik,
        coverage_start=coverage_start,
        coverage_end=coverage_end,
        chunks=chunks,
        events=events,
        source_rows=source_rows,
        amendment_rows_not_new_events=amendments,
        source_recent_nonempty=bool(recent["form"]),
    )


def nt_filing_snapshots(corpus, decisions, sessions, *, first_session_age=3, last_session_age=182):
    """Binary presence over an explicit completed-session event-age window."""
    if (
        isinstance(first_session_age, bool)
        or isinstance(last_session_age, bool)
        or not isinstance(first_session_age, int)
        or not isinstance(last_session_age, int)
        or first_session_age < 0
        or last_session_age < first_session_age
    ):
        raise ValueError("Ordered nonnegative integer session ages required")
    sessions = pd.DatetimeIndex(sessions)
    if (
        sessions.empty
        or sessions.tz is not None
        or sessions.has_duplicates
        or not sessions.is_monotonic_increasing
        or not sessions.equals(sessions.normalize())
    ):
        raise ValueError("Explicit ordered naive master session labels required")
    calendar = xcals.get_calendar("XNYS", start=sessions[0], end=sessions[-1])
    if not sessions.equals(calendar.sessions_in_range(sessions[0], sessions[-1])):
        raise ValueError("Complete actual XNYS session calendar required")
    if not {"decision", "decision_at"} <= set(decisions) or decisions.duplicated("decision").any():
        raise ValueError("Unique decisions and explicit clocks required")
    output = []
    for decision in decisions.itertuples(index=False):
        day = pd.Timestamp(decision.decision)
        cutoff = _utc([decision.decision_at], "decision_at")[0]
        if (
            day not in sessions
            or cutoff < calendar.session_close(day)
            or cutoff.tz_convert("America/New_York").date() != day.date()
        ):
            raise ValueError("Post-close same-session decision required")
        position = sessions.get_loc(day)
        row = dict(
            cik=corpus["cik"],
            decision=decision.decision,
            decision_at=cutoff.isoformat(),
            nt_presence=None,
            observed_known_events=0,
            observed_unknown_events=0,
            coverage_complete=False,
            status="unknown_insufficient_calendar",
        )
        if position < last_session_age:
            output.append(row)
            continue
        lower = sessions[position - last_session_age]
        upper = sessions[position - first_session_age]
        # A non-session filing maps to the first following session; the source
        # coverage check includes a conservative preceding-calendar-week buffer.
        source_lower = (lower - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
        source_upper = upper.strftime("%Y-%m-%d")
        complete = (
            corpus["source_recent_nonempty"]
            and corpus["coverage_start"] <= source_lower
            and corpus["coverage_end"] >= source_upper
        )
        bad = [
            chunk["name"]
            for chunk in corpus["chunks"]
            if chunk["start"] <= source_upper and chunk["end"] >= source_lower and chunk["status"] != "complete"
        ]
        complete = complete and not bad
        known = set()
        uncertain = set()
        for event in corpus["events"]:
            label = pd.Timestamp(event["filing_date"])
            anchor = sessions.searchsorted(label)
            if anchor >= len(sessions) or label < sessions[0]:
                continue
            age = position - anchor
            if not first_session_age <= age <= last_session_age:
                continue
            if pd.Timestamp(event["fallback_known_at"]) > cutoff:
                continue
            if event["status"] == "known" and pd.Timestamp(event["available_at"]) <= cutoff:
                known.add(event["accession"])
            else:
                uncertain.add(event["accession"])
        row.update(
            observed_known_events=len(known),
            observed_unknown_events=len(uncertain),
            coverage_complete=bool(complete),
            bad_source_chunks=bad,
        )
        if known:
            row.update(nt_presence=1, status="known_observed_original_NT")
        elif complete and not uncertain:
            row.update(nt_presence=0, status="known_zero_in_complete_source")
        else:
            row["status"] = "unknown_source_coverage_or_event_clock"
        output.append(row)
    return pd.DataFrame(output)
