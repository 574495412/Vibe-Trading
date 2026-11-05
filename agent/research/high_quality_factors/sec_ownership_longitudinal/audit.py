"""Issuer-observation coverage only; never an account or factor test."""
from __future__ import annotations

import collections
import hashlib
import json
import platform
import sys
from pathlib import Path

import exchange_calendars as xcals
import pandas as pd
import pyarrow

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data" / "sec_ownership_snapshot_a9c886a"
MEMBERSHIP = ROOT / "data" / "sp500_20261031" / "membership_intervals.parquet"
MANIFEST_HASH = "b21f03ff5e346ab1a7a6fe4ca6910de9e9fd1aec23a69439eab4cee7f2547095"
MEMBERSHIP_HASH = "1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_symbols(values: pd.Series) -> pd.Series:
    """Remove matching outer quote pairs only; never erase a one-sided quote."""
    result = values.astype("string").str.strip()
    while True:
        pairs = result.str.startswith('"', na=False) & result.str.endswith('"', na=False) & result.str.len().ge(2).fillna(False)
        if not pairs.any():
            return result
        result.loc[pairs] = result.loc[pairs].str.slice(1, -1).str.strip()


def inputs() -> tuple[dict, dict]:
    if sha(DATA / "snapshot.json") != MANIFEST_HASH or sha(MEMBERSHIP) != MEMBERSHIP_HASH:
        raise ValueError("source manifest or membership hash mismatch")
    manifest = json.loads((DATA / "snapshot.json").read_text())
    entries = {x["year"]: x["files"][0] for x in manifest["tables"]["insider_filings"]["manifests"]
               if 2006 <= x["year"] <= 2025 and len(x["files"]) == 1}
    if set(entries) != set(range(2006, 2026)):
        raise ValueError("incomplete annual manifests")
    for year, entry in entries.items():
        path = DATA / f"{year}.parquet"
        if path.stat().st_size != entry["size"] or sha(path) != entry["sha256"]:
            raise ValueError(f"annual file mismatch: {year}")
    return manifest, entries


def load_year(year: int) -> tuple[pd.DataFrame, dict]:
    frame = pd.read_parquet(DATA / f"{year}.parquet", columns=["filingDate", "availableAt", "availabilitySource", "issuerTicker", "issuerCik"])
    frame["filingDate"] = pd.to_datetime(frame["filingDate"], errors="raise")
    if frame["filingDate"].isna().any():
        raise ValueError(f"missing filing date: {year}")
    actual = pd.to_datetime(frame["availableAt"], errors="raise")
    # This Parquet field is naive: publisher's upstream Date represents UTC.
    if getattr(actual.dt, "tz", None) is not None:
        raise ValueError("unexpected timezone metadata")
    if (not frame["filingDate"].between(pd.Timestamp(year - 1, 12, 31), pd.Timestamp(year, 12, 31)).all()
            or actual.isna().any() or not actual.dt.year.eq(year).all()):
        raise ValueError(f"unexpected annual partition boundary: {year}")
    next_local_midnight = (frame["filingDate"] + pd.Timedelta(days=1)).dt.tz_localize("America/New_York")
    expected = (next_local_midnight - pd.Timedelta(milliseconds=1)).dt.tz_convert("UTC").dt.tz_localize(None)
    standard = frame["availabilitySource"].eq("sec_dataset_filing_date")
    avail = {
        "rows": int(len(frame)),
        "filing_year_counts": {str(k): int(v) for k, v in frame["filingDate"].dt.year.value_counts().sort_index().items()},
        "source_counts": {str(k): int(v) for k, v in frame["availabilitySource"].fillna("<missing>").value_counts().items()},
        "available_at_missing": int(actual.isna().sum()),
        "dataset_date_rule_mismatch": int((standard & actual.ne(expected)).sum()),
        "other_source_rows": int((~standard).sum()),
    }
    raw_ticker = normalize_symbols(frame["issuerTicker"])
    avail["remaining_outer_quote_rows"] = int((raw_ticker.str.startswith('"', na=False) | raw_ticker.str.endswith('"', na=False)).sum())
    raw_cik = frame["issuerCik"].astype("string").str.strip()
    valid_cik = raw_cik.str.fullmatch(r"[0-9]{1,10}", na=False)
    avail["invalid_issuer_cik_rows"] = int((~valid_cik).sum())
    avail["empty_ticker_rows"] = int((raw_ticker.isna() | raw_ticker.eq("")).sum())
    keep = valid_cik & raw_ticker.notna() & raw_ticker.ne("")
    output = pd.DataFrame({"date": frame.loc[keep, "filingDate"],
                           "ticker": raw_ticker[keep],
                           "cik": raw_cik[keep].str.zfill(10)})
    return output, avail


def main(output: Path) -> None:
    if xcals.__version__ != "4.13.2":
        raise ValueError("requires exchange_calendars 4.13.2")
    manifest, entries = inputs()
    intervals = pd.read_parquet(MEMBERSHIP)
    calendar = xcals.get_calendar("XNYS", start="2006-01-01", end="2026-01-05")
    sessions = pd.DatetimeIndex(calendar.schedule.index).tz_localize(None)
    days = [sessions[i] for i in range(len(sessions)-1)
            if 2006 <= sessions[i].year <= 2025 and sessions[i].month != sessions[i+1].month]
    if len(days) != 240:
        raise ValueError("calendar missing month ends")
    calendar_hash = hashlib.sha256("\n".join(str(x.date()) for x in days).encode()).hexdigest()
    months = []
    annual_availability = {}
    previous = pd.DataFrame(columns=["date", "ticker", "cik"])
    for year in range(2006, 2026):
        current, metadata = load_year(year)
        if len(pd.read_parquet(DATA / f"{year}.parquet", columns=["filingDate"])) != entries[year]["rows"]:
            raise ValueError(f"row count differs from manifest: {year}")
        annual_availability[str(year)] = metadata
        combined = current if previous.empty else pd.concat([previous, current], ignore_index=True)
        for day in (x for x in days if x.year == year):
            active = intervals[(intervals.start <= day) & (intervals.end.isna() | (intervals.end > day))]
            if active.ticker.isna().any() or active.ticker.duplicated().any():
                raise ValueError(f"bad membership labels on {day}")
            start = day - pd.DateOffset(months=12)
            observed = combined[(combined.date >= start) & (combined.date < day)]
            members = set(active.ticker)
            observed = observed[observed.ticker.isin(members)]
            groups = observed.groupby("ticker", sort=False)["cik"].agg(lambda s: sorted(set(s)))
            exceptions = []
            counts = collections.Counter()
            for ticker in sorted(members):
                ciks = groups.get(ticker, [])
                category = "none" if len(ciks) == 0 else ("one" if len(ciks) == 1 else "multiple")
                counts[category] += 1
                if category != "one":
                    exceptions.append({"ticker": ticker, "category": category, "ciks": ciks})
            months.append({"signal_date": str(day.date()), "window_start": str(start.date()),
                           "lookback_complete_in_download": bool(start >= pd.Timestamp("2006-01-01")),
                           "members": len(members), "counts": {k: counts[k] for k in ("one", "multiple", "none")},
                           "exceptions": exceptions})
        previous = current
    yearly = {}
    for year in range(2006, 2026):
        parts = [x for x in months if x["signal_date"].startswith(str(year))]
        yearly[str(year)] = {"member_label_months": sum(x["members"] for x in parts),
                             "months": len(parts), "incomplete_lookback_months": sum(not x["lookback_complete_in_download"] for x in parts),
                             "counts": {k: sum(x["counts"][k] for x in parts) for k in ("one", "multiple", "none")}}
    inputs()
    receipt = {"status": "ISSUER_OBSERVATIONS_ONLY_NOT_ADMITTED", "dataset_revision": "a9c886a49b957fa9a8d2382985a13d123c2c2757",
               "manifest_sha256": MANIFEST_HASH, "membership_sha256": MEMBERSHIP_HASH,
               "month_end_calendar_sha256": calendar_hash,
               "input_files": {str(y): {"sha256": v["sha256"], "bytes": v["size"], "rows": v["rows"]} for y, v in entries.items()},
               "code_sha256": sha(Path(__file__)), "protocol_sha256": sha(HERE / "PROTOCOL.md"),
               "runtime": {"python": platform.python_version(), "pandas": pd.__version__, "pyarrow": pyarrow.__version__, "exchange_calendars": xcals.__version__},
               "availability": annual_availability, "years": yearly, "months": months}
    output.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"status": receipt["status"], "years": yearly, "availability": annual_availability}, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
