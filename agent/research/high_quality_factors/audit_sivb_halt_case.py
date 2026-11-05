"""Audit a single known halt against pinned source data; no factor or P&L.

Official references are linked in SIVB_HALT_CASE_AUDIT.md. The halt timestamp
is an event time, not proof of the time any market participant learned it.
This does not assert continuous suspension or infer any order or settlement.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd


BASE = Path(__file__).resolve().parent
DATA = BASE / "data" / "sp500_20261031"
EXPECTED = {
    "prices.parquet": "65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26",
    "membership_intervals.parquet": "1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0",
    "no_trade_days.csv": "e6ce9efaeea91b3e3e8198a6a3b20bf56d217e82fe83c83b133fab27492de2f1",
}
DATES = ("2023-03-09", "2023-03-10", "2023-03-13", "2023-03-14")
NASDAQ_URL = "https://ir.nasdaq.com/news-releases/news-release-details/nasdaq-halts-svb-financial-group"
SEC_URL = "https://www.sec.gov/Archives/edgar/data/719739/000119312523073665/d485308d8k.htm"


def verify_sources(directory: Path) -> dict[str, str]:
    hashes = {}
    for name, expected in EXPECTED.items():
        digest = hashlib.sha256()
        with (directory / name).open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        actual = digest.hexdigest()
        if actual != expected:
            raise ValueError(f"source hash mismatch: {name}")
        hashes[name] = actual
    return hashes


def examine(prices: pd.DataFrame, flags: pd.DataFrame, intervals: pd.DataFrame) -> dict:
    """Compare row existence and numerical signs, never infer a real trade."""
    needed = {"ticker", "date", "open", "close", "volume", "source"}
    if not isinstance(prices, pd.DataFrame) or not needed <= set(prices):
        raise ValueError("required price columns absent")
    if not isinstance(flags, pd.DataFrame) or not {"ticker", "date"} <= set(flags):
        raise ValueError("required vendor-flag columns absent")
    if not isinstance(intervals, pd.DataFrame) or not {"ticker", "start", "end"} <= set(intervals):
        raise ValueError("required membership columns absent")
    px = prices.loc[prices.ticker == "SIVB"].copy()
    px["date"] = pd.to_datetime(px.date, errors="raise")
    if px.date.isna().any() or px.date.duplicated().any():
        raise ValueError("SIVB source dates missing or duplicated")
    expected_dates = pd.DatetimeIndex(pd.to_datetime(list(DATES)))
    px = px.loc[px.date.isin(expected_dates)].set_index("date").reindex(expected_dates)
    if px.ticker.isna().any() or px.source.isna().any():
        raise ValueError("one of the specified source rows is missing")
    for field in ("open", "close", "volume"):
        px[field] = pd.to_numeric(px[field], errors="raise")
    values = px[["open", "close", "volume"]].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("one of the specified source values is non-finite")
    fl = flags.loc[flags.ticker == "SIVB"].copy()
    fl["date"] = pd.to_datetime(fl.date, errors="raise")
    if fl.date.isna().any() or fl.date.duplicated().any():
        raise ValueError("SIVB flag dates missing or duplicated")
    flagged = set(fl.date)
    active = intervals.loc[intervals.ticker == "SIVB"].copy()
    active["start"] = pd.to_datetime(active.start, errors="raise")
    active["end"] = pd.to_datetime(active.end, errors="raise")
    if len(active) != 1 or active.start.isna().any():
        raise ValueError("unexpected SIVB membership interval")
    member = active.iloc[0]
    records = []
    prior_close = float(px.iloc[0]["close"])
    for i, day in enumerate(expected_dates):
        row = px.loc[day]
        records.append({
            "date": day.date().isoformat(),
            "source": str(row.source),
            "open_positive": bool(row.open > 0),
            "close_positive": bool(row.close > 0),
            "volume_positive": bool(row.volume > 0),
            "open_equals_2023_03_09_close": bool(float(row.open) == prior_close),
            "close_equals_2023_03_09_close": bool(float(row.close) == prior_close),
            "vendor_no_trade_flag": bool(day in flagged),
            "source_membership_interval_active": bool(member.start <= day and (pd.isna(member.end) or day < member.end)),
        })
    ny = ZoneInfo("America/New_York")
    halt = datetime(2023, 3, 10, 8, 35, 18, tzinfo=ny)
    regular_open = datetime(2023, 3, 10, 9, 30, tzinfo=ny)
    case = records[1]
    return {
        "case": "SIVB 2023-03-10 regular-session opening",
        "dataset_rows": records,
        "external_evidence": {
            "nasdaq_halt_release": NASDAQ_URL,
            "halt_time_new_york": halt.isoformat(),
            "regular_open_new_york": regular_open.isoformat(),
            "halt_time_precedes_open": halt < regular_open,
            "issuer_form_8k": SEC_URL,
            "issuer_document_signed_date": "2023-03-17",
            "evidence_checked_by": "web text, 2026-11-03 Asia/Shanghai; source pages not stored or hashed",
        },
        "finding": {
            "positive_open_in_package_on_halt_date": case["open_positive"],
            "vendor_no_trade_flag_on_halt_date": case["vendor_no_trade_flag"],
            "package_label_active_on_halt_date": case["source_membership_interval_active"],
            "execution_status": "UNKNOWN: positive row and absent vendor flag do not prove a regular-open fill",
        },
        "limitations": [
            "Halt event time is not an announcement availability timestamp.",
            "The examined official statements do not independently certify every later session or price.",
            "No permanent-ID mapping, end-to-end halt archive, fill, delisting payout, strategy signal or P&L is established.",
            "Membership is from the vendor's later reconstructed interval, not verified point-in-time membership.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    hashes = verify_sources(args.data_dir)
    import pyarrow.dataset as ds

    predicate = ((ds.field("ticker") == "SIVB")
                 & (ds.field("date") >= datetime(2023, 3, 9))
                 & (ds.field("date") < datetime(2023, 3, 15)))
    prices = ds.dataset(args.data_dir / "prices.parquet", format="parquet").to_table(
        columns=["ticker", "date", "open", "close", "volume", "source"], filter=predicate
    ).to_pandas()
    flags = pd.read_csv(args.data_dir / "no_trade_days.csv", parse_dates=["date"])
    intervals = pd.read_parquet(args.data_dir / "membership_intervals.parquet")
    result = examine(prices, flags, intervals)
    if verify_sources(args.data_dir) != hashes:
        raise RuntimeError("input files changed during case audit")
    result["source_hashes"] = hashes
    result["input_integrity"] = "SHA-256 checked before and after reading"
    content = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(content)
    print(content, end="")


if __name__ == "__main__":
    main()
