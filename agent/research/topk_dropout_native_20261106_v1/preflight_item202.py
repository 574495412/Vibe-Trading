"""Audit SEC item 2.02 clock coverage before computing any event-return score."""

from pathlib import Path

import exchange_calendars as xcals
import pandas as pd

from run_native import HERE, PRIOR, read, save, sha


def sealed_filings(submission, sources):
    assert sha(submission) == sources[str(submission)]
    records = read(submission)["filings"]
    yield records["recent"]
    for shard in records.get("files", []):
        path = submission.parent / shard["name"]
        if str(path) in sources:
            assert sha(path) == sources[str(path)]
            yield read(path)


def event_windows(submission, sources, closes):
    seen = {}
    for records in sealed_filings(submission, sources):
        fields = (records[k] for k in ("form", "items", "accessionNumber", "acceptanceDateTime", "reportDate"))
        for form, items, accession, accepted, event_date in zip(*fields, strict=True):
            if form != "8-K" or "2.02" not in (items or "").split(",") or not accepted or not event_date:
                continue
            assert accession not in seen or seen[accession] == (accepted, event_date)
            seen[accession] = accepted, event_date
    windows = []
    for accession, (accepted, event_date) in seen.items():
        time = pd.Timestamp(accepted)
        if time.tzinfo is None or pd.isna(time):
            continue
        known = time.tz_convert("UTC") + pd.Timedelta(hours=1)
        # Archive is in UTC. Price availability is the calendar's actual close,
        # including early closes. Require the following session to be complete.
        center = closes.searchsorted(known, side="right")
        if 2 <= center < len(closes) - 1:
            windows.append((closes[center + 1], known, accession, event_date))
    return sorted(windows)


def main():
    archive = HERE.parent / "quarterly_earnings_inputs_20261105_v1/readiness_summary_v2.json"
    sources = read(archive)["sources"]
    provenance = {Path(path).parent.name: Path(path) for path in sources if path.endswith("/submissions.json")}
    members = read(PRIOR / "protocol.json")["issuer_members"]
    score_path = PRIOR / "inputs/US/factors/MOM.csv"
    eligible = pd.read_csv(score_path, index_col=0, parse_dates=True).notna()
    symbol_to_cik = {f"{symbols[0]}.US": cik for cik, symbols in members.items() if len(symbols) == 1}
    assert eligible.columns.isin(symbol_to_cik).all()
    schedule = xcals.get_calendar("XNYS", start="2020-01-01", end="2026-10-01").schedule.loc["2022-10-01":"2026-09-30"]
    closes = pd.DatetimeIndex(schedule.close)
    cache = {symbol: event_windows(provenance[symbol_to_cik[symbol]], sources, closes) for symbol in eligible.columns}
    counts = {}
    for date, mask in eligible.iterrows():
        cutoff = schedule.loc[date, "close"]
        earliest = cutoff - pd.Timedelta(days=90)
        active = list(mask[mask].index)
        covered = sum(any(earliest <= known <= end <= cutoff for end, known, _, _ in cache[s]) for s in active)
        counts[str(date.date())] = {"eligible": len(active), "has_completed_filing_window": covered}
    out = HERE / "runtime/item202_preflight_v1.json"
    assert not out.exists(), out
    save(
        out,
        {
            "archive": str(archive),
            "archive_sha256": sha(archive),
            "eligible_panel_sha256": sha(score_path),
            "mapped_symbols": len(cache),
            "symbols_with_any_window": sum(bool(v) for v in cache.values()),
            "complete_window_rows": sum(len(v) for v in cache.values()),
            "eligible_cells": sum(row["eligible"] for row in counts.values()),
            "covered_cells": sum(row["has_completed_filing_window"] for row in counts.values()),
            "by_decision": counts,
            "return_scores_computed": False,
            "source": "https://www.sec.gov/file/form8-kpdf",
        },
    )


if __name__ == "__main__":
    main()
