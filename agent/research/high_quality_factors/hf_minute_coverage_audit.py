"""Two-date source-label minute-bar coverage, never a factor or fill test."""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import exchange_calendars as xcals
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "hf_ohlcv_ef1551b"
MEMBERSHIP = ROOT / "data" / "sp500_20261031" / "membership_intervals.parquet"
EXPECTED = {
    "2005-01.parquet": "07dfea452f604216642f568fdcbff81f3f7f4c574bfa4c8ccc2a261e1da3bff5",
    "2023-03.parquet": "fdf67c1fe00c047b81b2c2063e35ba321509af3daa56ce014d1f5031e8bb0600",
    "membership_intervals.parquet": "1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0",
}
EXAMPLES = {"2005-01-03": ["AAPL", "IBM", "LEH"], "2023-03-10": ["SIVB", "AAPL"]}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def check_hashes() -> None:
    for name, expected in EXPECTED.items():
        actual = digest(MEMBERSHIP if name == MEMBERSHIP.name else DATA / name)
        if actual != expected:
            raise ValueError(f"sha256 mismatch: {name}")


def positive(value) -> bool:
    return not isinstance(value, bool) and value is not None and math.isfinite(float(value)) and float(value) > 0


def summarize(day: str, active: list[str], table: pa.Table, start: pd.Timestamp, end: pd.Timestamp) -> dict:
    """Summarize explicit source labels and already date-filtered minute rows."""
    if len(set(active)) != len(active):
        raise ValueError("duplicate active labels")
    frame = table.to_pandas()
    if frame["timestamp"].isna().any() or frame["ticker"].isna().any():
        raise ValueError("missing minute timestamp or ticker")
    if not set(frame["ticker"]).issubset(set(active) | set(EXAMPLES[day])):
        raise ValueError("minute selection contains unexpected label")
    examples_frame = frame
    frame = frame[frame.ticker.isin(active)]
    regular = frame[(frame.timestamp >= start) & (frame.timestamp < end)].copy()
    opening = regular[regular.timestamp == start].copy()
    opening["positive_open_and_volume"] = [positive(o) and positive(v) for o, v in zip(opening.open, opening.volume)]
    all_counts = frame.groupby("ticker").size().to_dict()
    reg_counts = regular.groupby("ticker").size().to_dict()
    open_counts = opening.groupby("ticker").size().to_dict()
    positive_labels = set(opening.loc[opening.positive_open_and_volume, "ticker"])
    missing_0930 = sorted(set(active) - set(open_counts))
    missing_day = sorted(set(active) - set(all_counts))
    duplicates = {name: int(n) for name, n in open_counts.items() if n > 1}
    late_only = sorted(name for name in missing_0930 if reg_counts.get(name, 0) > 0)
    examples_regular = examples_frame[(examples_frame.timestamp >= start) &
                                      (examples_frame.timestamp < end)].sort_values(
                                          ["ticker", "timestamp"], kind="mergesort")
    examples = {}
    for name in EXAMPLES[day]:
        subset = examples_regular[examples_regular.ticker == name]
        all_example = examples_frame[examples_frame.ticker == name].sort_values("timestamp", kind="mergesort")
        at_open_example = subset[subset.timestamp == start]
        first = subset.iloc[0] if not subset.empty else None
        last = all_example.iloc[-1] if not all_example.empty else None
        examples[name] = {"member_label": name in active,
                          "local_day_rows": int(len(all_example)),
                          "regular_rows": int(len(subset)),
                          "open_rows": int(len(at_open_example)),
                          "last_local_day_timestamp_utc": None if last is None else last.timestamp.isoformat(),
                          "first_regular": None if first is None else {
                              "timestamp_utc": first.timestamp.isoformat(),
                              "open": float(first.open) if positive(first.open) else None,
                              "volume": float(first.volume) if positive(first.volume) else None}}
    return {"member_labels": len(active), "with_local_day_row": len(all_counts),
            "with_regular_row": len(reg_counts), "with_exact_open_row": len(open_counts),
            "with_positive_exact_open_and_volume": len(positive_labels),
            "without_open_but_later_regular": len(late_only),
            "without_any_day_row": missing_day, "without_open_row": missing_0930,
            "later_regular_without_open": late_only, "duplicate_open_labels": duplicates,
            "examples": examples}


def main(output: Path) -> None:
    if xcals.__version__ != "4.13.2":
        raise ValueError("requires exchange_calendars 4.13.2")
    check_hashes()
    membership = pd.read_parquet(MEMBERSHIP)
    calendar = xcals.get_calendar("XNYS", start="2005-01-01", end="2023-03-11")
    results = {}
    for day in EXAMPLES:
        session = pd.Timestamp(day)
        active = sorted(membership.loc[(membership.start <= session) &
                        (membership.end.isna() | (session < membership.end)), "ticker"])
        if not active or len(set(active)) != len(active):
            raise ValueError("missing or duplicated source membership")
        start, end = calendar.session_open(session), calendar.session_close(session)
        local_begin = session.tz_localize("America/New_York").tz_convert("UTC")
        local_end = (session + pd.Timedelta(days=1)).tz_localize("America/New_York").tz_convert("UTC")
        path = DATA / f"{day[:7]}.parquet"
        dataset = ds.dataset(path, format="parquet")
        predicate = ((ds.field("timestamp") >= local_begin.to_pydatetime()) &
                     (ds.field("timestamp") < local_end.to_pydatetime()) &
                     ds.field("ticker").isin(sorted(set(active) | set(EXAMPLES[day]))))
        table = dataset.to_table(columns=["ticker", "timestamp", "open", "volume"], filter=predicate)
        results[day] = {"session_open_utc": start.isoformat(), "session_close_utc": end.isoformat(),
                        **summarize(day, active, table, start, end)}
    check_hashes()
    receipt = {"status": "NOT_ADMITTED", "source_revision": "ef1551b11d8ee3e35c7521cf36deee155b43e77d",
               "input_sha256": EXPECTED, "protocol_sha256": digest(ROOT / "HF_MINUTE_COVERAGE_PROTOCOL.md"),
               "script_sha256": digest(Path(__file__)), "calendar": "exchange_calendars 4.13.2 XNYS",
               "dates": results}
    output.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: {n: v for n, v in values.items() if not isinstance(v, (dict, list))}
                      for k, values in results.items()}, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
