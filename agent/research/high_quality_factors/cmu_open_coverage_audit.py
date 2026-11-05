"""Coverage-only comparison of two frozen history sources, not a price merge.

CMU's sample was collected circa 2007 and can exclude earlier delistings.
Exact ticker equality does not prove security identity or real tradability.
No factor values, returns, fills or portfolio statistics are computed.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import io
import json
import math
import tarfile
from datetime import datetime
from pathlib import Path, PurePosixPath

import pandas as pd


ROOT = Path(__file__).resolve().parent
CMU = ROOT / "data/cmu_stock_history_2007/history.tar.gz"
SYMBOLS = ROOT / "data/cmu_stock_history_2007/history_symbols.txt"
PRICES = ROOT / "data/sp500_20261031/prices.parquet"
MEMBERSHIP = ROOT / "data/sp500_20261031/membership_intervals.parquet"
EXPECTED = {
    "cmu_archive": "0c57ced65ffc0b2f79e2d0962f09581377d3e442bbafd9fca60b6cd06cf01813",
    "cmu_symbols": "6486f741bf6b674df2c562a818dc6af7a0436a0c0d769d41859f283ddae92d62",
    "john_prices": "65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26",
    "john_membership": "1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0",
}


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _positive(value):
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def parse_rows(data: bytes, needed_dates: set[str]) -> dict[str, float | None]:
    """Read only exact date/open fields from DATE,PRICE,VOLUME,OPEN,LOW,HIGH."""
    found = {}
    with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="strict") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            fields = line.rstrip("\r\n").split(",")
            if len(fields) != 6:
                raise ValueError("unexpected CMU source row width")
            day = fields[0].strip()
            if day not in needed_dates:
                continue
            if day in found:
                raise ValueError("duplicate CMU ticker/date")
            found[day] = _positive(fields[3])
    return found


def compare(pairs: pd.DataFrame, cmu_opens: dict[tuple[str, str], float]) -> dict:
    """Count valid opens and same-label overlaps without modifying source data."""
    required = {"signal", "next", "ticker", "original_open"}
    if not required <= set(pairs):
        raise ValueError("missing comparison fields")
    if pairs.duplicated(["signal", "ticker"]).any():
        raise ValueError("duplicate signal ticker")
    rows = []
    for year, frame in pairs.groupby(pairs.signal.dt.year, sort=True):
        missing = recovered = overlaps = same_basis = 0
        for r in frame.itertuples(index=False):
            original = _positive(r.original_open)
            potential = cmu_opens.get((r.ticker, str(r.next.date())))
            if original is None:
                missing += 1
                if potential is not None:
                    recovered += 1
            elif potential is not None:
                overlaps += 1
                if math.isclose(original, potential, rel_tol=0.01, abs_tol=0.01):
                    same_basis += 1
        rows.append({"year": int(year), "signal_member_pairs": len(frame),
                     "original_missing_or_invalid_next_open": missing,
                     "exact_label_cmu_positive_open_for_missing": recovered,
                     "both_sources_positive": overlaps,
                     "both_positive_within_1pct_or_1cent": same_basis})
    return {"years": rows,
            "interpretation": "exact ticker/date overlap is coverage evidence only, not security mapping or a fill",
            "limitations": ["CMU was collected in 2007 and earlier delistings can be absent",
                "reported raw basis is not independently verified", "dates after 2006 have no CMU prices",
                "actions, entitlement, settlement, halts and publication times remain unverified",
                "data licenses and redistribution permissions are unresolved"]}


def run(cmu: Path, symbols: Path, prices: Path, membership: Path) -> dict:
    import exchange_calendars as xcals
    import pyarrow.dataset as ds

    paths = {"cmu_archive": cmu, "cmu_symbols": symbols, "john_prices": prices,
             "john_membership": membership}
    if importlib.metadata.version("exchange_calendars") != "4.13.2":
        raise ValueError("exchange_calendars 4.13.2 is required")
    if {key: file_hash(path) for key, path in paths.items()} != EXPECTED:
        raise ValueError("input hash mismatch")
    sessions = pd.DatetimeIndex(xcals.get_calendar("XNYS", start="2005-01-01", end="2007-01-10").schedule.index)
    locations = [i for i in range(len(sessions)-1) if sessions[i].year in (2005, 2006)
                 and sessions[i].month != sessions[i+1].month]
    if len(locations) != 24:
        raise ValueError("unexpected number of 2005-2006 month ends")
    intervals = pd.read_parquet(membership)
    data = []
    for i in locations:
        t, nxt = sessions[i], sessions[i+1]
        eligible = intervals.loc[(intervals.start <= t) & (intervals.end.isna() | (t < intervals.end)), ["ticker"]].copy()
        if eligible.ticker.duplicated().any():
            raise ValueError("overlapping membership intervals")
        eligible["signal"] = t
        eligible["next"] = nxt
        data.append(eligible)
    pairs = pd.concat(data, ignore_index=True)
    raw = ds.dataset(prices, format="parquet")
    days = sorted({sessions[i+1].to_pydatetime() for i in locations})
    query = ds.field("date").isin(days)
    original = raw.to_table(columns=["date", "ticker", "open"], filter=query).to_pandas()
    original = original.rename(columns={"date": "next", "open": "original_open"})
    pairs = pairs.merge(original, on=["next", "ticker"], how="left", validate="many_to_one")
    desired = {ticker: set(group.next.dt.strftime("%Y-%m-%d")) for ticker, group in pairs.groupby("ticker")}
    cmu_opens, seen = {}, set()
    with tarfile.open(cmu, mode="r|gz") as archive:
        for item in archive:
            path = PurePosixPath(item.name)
            if not item.isfile() or len(path.parts) != 2 or path.parts[0] != "history" or path.suffix != ".csv":
                continue
            label = path.stem
            if label not in desired:
                continue
            if label in seen:
                raise ValueError("duplicate CMU ticker file")
            seen.add(label)
            data = archive.extractfile(item)
            if data is None:
                raise ValueError("cannot read CMU ticker file")
            for day, value in parse_rows(data.read(), desired[label]).items():
                if value is not None:
                    cmu_opens[(label, day)] = value
    if {key: file_hash(path) for key, path in paths.items()} != EXPECTED:
        raise ValueError("source changed during audit")
    return {"source_hashes": EXPECTED, "calendar": "exchange_calendars 4.13.2 XNYS",
            "cmu_source": "https://www.cs.cmu.edu/~pavlo/datasets/stocks/",
            "signal_dates": 24, "matched_archive_labels": len(seen),
            "status": "NOT_ADMITTED", "audit": compare(pairs, cmu_opens)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(CMU, SYMBOLS, PRICES, MEMBERSHIP)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
