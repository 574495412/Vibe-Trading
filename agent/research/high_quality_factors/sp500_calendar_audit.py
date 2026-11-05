"""Compare the frozen package's SPY dates to a pinned XNYS reference.

This is a source-date check only: it does not validate stock membership,
prices, tradability, publication time or the exchange's official record.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "data/sp500_20261031/prices.parquet"
EXPECTED_SHA256 = "65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26"
CALENDAR_VERSION = "4.13.2"


def compare_dates(spy, expected):
    """Compare a SPY table with an explicitly supplied reference date index."""
    if not isinstance(spy, pd.DataFrame) or not {"date", "open", "close"} <= set(spy.columns):
        raise ValueError("SPY table requires date, open and close")
    if not isinstance(expected, pd.DatetimeIndex) or expected.tz is not None or expected.hasnans:
        raise ValueError("reference must be timezone-naive session dates")
    if not expected.is_unique or not expected.is_monotonic_increasing or not expected.equals(expected.normalize()):
        raise ValueError("reference session dates must be unique, normalized and sorted")
    raw_dates = pd.to_datetime(spy["date"], errors="raise")
    if raw_dates.isna().any() or raw_dates.dt.tz is not None or not raw_dates.equals(raw_dates.dt.normalize()):
        raise ValueError("SPY dates must be valid, naive and normalized")
    duplicates = sorted(str(d.date()) for d in raw_dates[raw_dates.duplicated(keep=False)].drop_duplicates())
    observed = pd.DatetimeIndex(raw_dates.unique()).sort_values()
    expected_set, observed_set = set(expected), set(observed)
    prices = spy[["open", "close"]].apply(pd.to_numeric, errors="coerce")
    valid = np.isfinite(prices.to_numpy(dtype=float)).all(axis=1) & (prices.to_numpy(dtype=float) > 0).all(axis=1)
    return {
        "reference_session_count": len(expected),
        "spy_row_count": len(spy),
        "spy_unique_dates": len(observed),
        "missing_from_spy": sorted(str(d.date()) for d in expected_set - observed_set),
        "outside_reference": sorted(str(d.date()) for d in observed_set - expected_set),
        "duplicate_dates": duplicates,
        "nonpositive_or_missing_spy_open_or_close_rows": int((~valid).sum()),
    }


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def audit(path):
    # Importing the optional calendar and parquet reader happens only when used.
    import exchange_calendars as calendars
    import pyarrow.dataset as ds

    if importlib.metadata.version("exchange_calendars") != CALENDAR_VERSION:
        raise ValueError("unexpected exchange_calendars version")
    if _sha256(path) != EXPECTED_SHA256:
        raise ValueError("price file differs from frozen source")
    data = ds.dataset(path, format="parquet")
    filt = ((ds.field("ticker") == "SPY") & (ds.field("date") >= datetime(2004, 1, 1))
            & (ds.field("date") < datetime(2026, 1, 1)))
    spy = data.to_table(columns=["date", "open", "close"], filter=filt).to_pandas()
    if _sha256(path) != EXPECTED_SHA256:
        raise ValueError("price file changed during the audit")
    schedule = calendars.get_calendar("XNYS", start="2004-01-01", end="2025-12-31").schedule
    expected = pd.DatetimeIndex(schedule.index).tz_localize(None).normalize()
    result = compare_dates(spy, expected)
    raw_schedule = "".join(
        f"{day.date().isoformat()}|{pd.Timestamp(op).isoformat()}|{pd.Timestamp(cl).isoformat()}\n"
        for day, op, cl in zip(schedule.index, schedule["open"], schedule["close"])
    ).encode("utf-8")
    return {
        "source_price_sha256": EXPECTED_SHA256,
        "calendar_source": "exchange_calendars XNYS, third-party and not official exchange certification",
        "calendar_version": CALENDAR_VERSION,
        "window": ["2004-01-01", "2025-12-31"],
        "schedule_sha256": hashlib.sha256(raw_schedule).hexdigest(),
        "date_comparison": result,
        "coverage_status": "match" if not (result["missing_from_spy"] or result["outside_reference"] or result["duplicate_dates"]) else "discrepancy",
        "limitations": ["SPY is a proxy, not all securities", "no PIT, price accuracy or trading permission is inferred",
                        "source and third-party calendar may share upstream errors"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = json.dumps(audit(args.prices), indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(report)
    print(report, end="")


if __name__ == "__main__":
    main()
