"""Data-only admission checks for the pinned 2026-10-31 public S&P package.

No factor, forward return, trade, P&L or economic result is calculated. The
package has incomplete identity, point-in-time publication, payment and price
basis evidence, so a numerical price-coverage check must never admit it to the
frozen account contract. Later opening data is counted only as a coverage
diagnostic and cannot be used to decide eligibility at the signal close.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd


BASE = Path(__file__).resolve().parent
DATA = BASE / "data" / "sp500_20261031"
EXPECTED = {
    "prices.parquet": "65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26",
    "membership_intervals.parquet": "1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0",
    "no_trade_days.csv": "e6ce9efaeea91b3e3e8198a6a3b20bf56d217e82fe83c83b133fab27492de2f1",
}


def verify_inputs(data: Path) -> dict[str, str]:
    """Pin original file bytes before opening any rows."""
    result = {}
    for name, expected in EXPECTED.items():
        digest = hashlib.sha256()
        with (data / name).open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        actual = digest.hexdigest()
        if actual != expected:
            raise ValueError(f"input hash mismatch: {name}")
        result[name] = actual
    return result


def month_end_positions(sessions: pd.DatetimeIndex, first: int, last: int) -> list[int]:
    if (not isinstance(sessions, pd.DatetimeIndex) or sessions.tz is not None
            or sessions.hasnans or not sessions.is_unique or not sessions.is_monotonic_increasing):
        raise ValueError("expected an ordered, unique naive session-date calendar")
    positions = [i for i in range(len(sessions) - 1)
                 if first <= sessions[i].year <= last
                 and (sessions[i].year, sessions[i].month) !=
                 (sessions[i + 1].year, sessions[i + 1].month)]
    expected = [(y, m) for y in range(first, last + 1) for m in range(1, 13)]
    if [(sessions[i].year, sessions[i].month) for i in positions] != expected:
        raise ValueError("calendar does not cover every specified month-end and next session")
    if not positions or positions[0] < 252:
        raise ValueError("calendar lacks the 252-session warm-up")
    return positions


def audit_months(sessions: pd.DatetimeIndex, positions: list[int], intervals: pd.DataFrame,
                 prices: pd.DataFrame, no_trade: pd.DataFrame) -> dict:
    """Count data coverage only; no prices are compared with later prices.

    The next opening is inspected solely as a separately labelled retrospective
    coverage statistic. It must not be fed back into signal eligibility.
    """
    if not {"ticker", "start", "end"} <= set(intervals):
        raise ValueError("missing membership interval columns")
    if not {"ticker", "date", "adj_close", "open", "source"} <= set(prices):
        raise ValueError("missing price columns")
    # pd.to_numeric(True) yields 1, falsely counting a boolean as a positive
    # price. The public callable must reject it, including in extension dtypes;
    # missing and nonnumeric observations retain their existing coverage rules.
    for name in ("adj_close", "open"):
        values = prices[name]
        if (pd.api.types.is_bool_dtype(values.dtype)
                or (not pd.api.types.is_numeric_dtype(values.dtype)
                    and any(isinstance(x, (bool, np.bool_)) for x in values.array))):
            raise ValueError(f"{name} prices must not contain booleans")
        if (pd.api.types.is_complex_dtype(values.dtype)
                or (not pd.api.types.is_numeric_dtype(values.dtype)
                    and any(isinstance(x, (complex, np.complexfloating)) for x in values.array))):
            raise ValueError(f"{name} prices must not contain complex values")
    if not {"ticker", "date", "kind"} <= set(no_trade):
        raise ValueError("missing no-trade columns")
    if prices.duplicated(["ticker", "date"]).any() or no_trade.duplicated(["ticker", "date"]).any():
        raise ValueError("duplicate security/date price or no-trade record")
    if intervals[["ticker", "start"]].isna().any().any() or prices[["ticker", "date"]].isna().any().any():
        raise ValueError("missing interval or price keys")
    if not positions or positions != sorted(set(positions)):
        raise ValueError("signal positions must be nonempty, unique and increasing")
    if (intervals.end.notna() & (intervals.end <= intervals.start)).any():
        raise ValueError("membership intervals must have positive duration")
    frames = []
    for pos in positions:
        if pos < 252 or pos + 1 >= len(sessions):
            raise ValueError("signal lacks warm-up or next session")
        day = sessions[pos]
        active = intervals.loc[(intervals.start <= day) & (intervals.end.isna() | (day < intervals.end)), ["ticker"]].copy()
        if active.empty:
            raise ValueError("membership is empty on a signal session")
        if active.ticker.duplicated().any():
            raise ValueError("overlapping membership intervals")
        active["signal"] = day
        active["lag21"] = sessions[pos - 21]
        active["lag252"] = sessions[pos - 252]
        active["next"] = sessions[pos + 1]
        frames.append(active)
    panel = pd.concat(frames, ignore_index=True)
    vendor_flags = no_trade[["ticker", "date"]].assign(vendor_no_trade=True)
    for key in ("signal", "lag21", "lag252", "next"):
        q = prices[["ticker", "date", "adj_close", "open", "source"]].rename(columns={
            "date": key, "adj_close": f"{key}_adj", "open": f"{key}_open", "source": f"{key}_source"})
        panel = panel.merge(q, on=["ticker", key], how="left", validate="many_to_one")
        flagged = vendor_flags.rename(columns={"date": key, "vendor_no_trade": f"{key}_no_trade"})
        panel = panel.merge(flagged, on=["ticker", key], how="left", validate="many_to_one")
        panel[f"{key}_no_trade"] = panel[f"{key}_no_trade"].eq(True)

    for key in ("signal", "lag21", "lag252"):
        value = pd.to_numeric(panel[f"{key}_adj"], errors="coerce")
        panel[f"{key}_adj_valid"] = np.isfinite(value) & (value > 0)
    op = pd.to_numeric(panel["next_open"], errors="coerce")
    panel["next_open_positive"] = np.isfinite(op) & (op > 0)
    panel["three_price_endpoints_valid"] = panel[["signal_adj_valid", "lag21_adj_valid", "lag252_adj_valid"]].all(axis=1)
    panel["three_endpoints_without_vendor_flag"] = panel["three_price_endpoints_valid"] & ~panel[["signal_no_trade", "lag21_no_trade", "lag252_no_trade"]].any(axis=1)
    panel["next_positive_and_not_vendor_flag"] = panel["next_open_positive"] & ~panel["next_no_trade"]

    yearly = []
    for year, group in panel.groupby(panel.signal.dt.year, sort=True):
        counts = {
            "year": int(year), "member_signal_pairs": int(len(group)),
            "signal_sessions": int(group.signal.nunique()),
        }
        for key in ("signal_adj_valid", "lag21_adj_valid", "lag252_adj_valid",
                    "three_price_endpoints_valid", "three_endpoints_without_vendor_flag",
                    "signal_no_trade", "lag21_no_trade", "lag252_no_trade",
                    "next_open_positive", "next_no_trade", "next_positive_and_not_vendor_flag"):
            counts[key] = int(group[key].sum())
        counts["next_open_source_counts"] = {
            str(name): int(n) for name, n in group.next_source.fillna("<missing>").value_counts().items()
        }
        yearly.append(counts)
    return {
        "years": yearly,
        "totals": {name: int(panel[name].sum()) for name in
                   ("signal_no_trade", "lag21_no_trade", "lag252_no_trade", "next_no_trade",
                    "three_price_endpoints_valid", "three_endpoints_without_vendor_flag",
                    "next_open_positive", "next_positive_and_not_vendor_flag")},
        "member_signal_pairs": int(len(panel)), "signal_sessions": len(positions),
        "identity": "UNKNOWN: source labels are not verified permanent security IDs",
        "membership_point_in_time": "UNKNOWN: publication and revision times absent",
        "adjusted_price_vintage": "UNKNOWN: split/dividend-adjustment history is retrospective",
        "execution": "NOT_ADMITTED: raw-open basis, nontrade coverage, liquidity and fill evidence are incomplete",
        "events": "NOT_ADMITTED: payment timing, delisting terms and completeness are unavailable",
        "candidate_economic_quality": "UNKNOWN: no factor, return or account was evaluated",
        "important_limitations": [
            "Vendor no-trade flags are not an exhaustive halt or tradability record.",
            "A positive next open does not establish an executable raw price or a fill.",
            "Retrospective next-open coverage must not determine the signal-time selection.",
            "Membership intervals are source-reconstructed, not independently verified PIT history.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    script_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    source_hashes = verify_inputs(args.data_dir)
    if importlib.metadata.version("exchange_calendars") != "4.13.2":
        raise RuntimeError("exchange_calendars==4.13.2 is required")
    import exchange_calendars as xcals
    import pyarrow.dataset as ds

    schedule = xcals.get_calendar("XNYS", start="2004-01-01", end="2026-01-05").schedule
    sessions = pd.DatetimeIndex(schedule.index)
    positions = month_end_positions(sessions, 2005, 2025)
    needed = sorted({sessions[p + d].to_pydatetime() for p in positions for d in (0, -21, -252, 1)})
    px = ds.dataset(args.data_dir / "prices.parquet", format="parquet")
    prices = px.to_table(columns=["ticker", "date", "adj_close", "open", "source"],
                         filter=ds.field("date").isin(needed)).to_pandas()
    intervals = pd.read_parquet(args.data_dir / "membership_intervals.parquet")
    flags = pd.read_csv(args.data_dir / "no_trade_days.csv", parse_dates=["date"])
    result = audit_months(sessions, positions, intervals, prices, flags)
    if verify_inputs(args.data_dir) != source_hashes:
        raise RuntimeError("source files changed during the audit")
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != script_hash:
        raise RuntimeError("audit source file changed during the run")
    schedule_lines = "".join(f"{d.date()}|{o.isoformat()}|{c.isoformat()}\n"
                             for d, o, c in zip(schedule.index, schedule.open, schedule.close))
    receipt = {"source_hashes": source_hashes, "source_hashes_checked": "before_and_after_read",
               "audit_script_sha256": script_hash,
               "runtime": {"python": sys.version.split()[0], "pandas": pd.__version__,
                           "numpy": np.__version__, "pyarrow": importlib.metadata.version("pyarrow")},
               "calendar_reference": "exchange_calendars XNYS",
               "calendar_version": "4.13.2", "calendar_range": ["2004-01-01", "2026-01-05"],
               "calendar_sha256": hashlib.sha256(schedule_lines.encode()).hexdigest(),
               "admission_status": "NOT_ADMITTED", "audit": result}
    args.output.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"output": str(args.output), "admission_status": receipt["admission_status"],
                      "member_signal_pairs": result["member_signal_pairs"],
                      "signal_sessions": result["signal_sessions"], "totals": result["totals"]}, indent=2))


if __name__ == "__main__":
    main()
