"""Export missing source-label/date inputs from the pinned S&P package.

Data inventory only. Future open availability must not select a signal universe.
One endpoint CSV row represents one member/signal pair with at least one invalid
adjusted-close endpoint; individual missing endpoint counts may be higher.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from research.high_quality_factors.sp500_admission_preflight import (
    DATA, month_end_positions, verify_inputs,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_OUTPUT = ROOT / "data/public_backfill_20261104/inventory"
BASELINE = ROOT / "SP500_ADMISSION_PREFLIGHT_20261031.json"
BASELINE_SHA = "05702686ebff91fc5065a8c9396ef8692fd0332478cad401a7f1dca585c62f5b"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def build_inventory() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    if importlib.metadata.version("exchange_calendars") != "4.13.2":
        raise ValueError("exchange_calendars 4.13.2 is required")
    if sha(BASELINE) != BASELINE_SHA:
        raise ValueError("baseline receipt hash mismatch")
    inputs = verify_inputs(DATA)
    schedule = xcals.get_calendar("XNYS", start="2004-01-01", end="2026-01-05").schedule
    sessions = pd.DatetimeIndex(schedule.index)
    positions = month_end_positions(sessions, 2005, 2025)
    intervals = pd.read_parquet(DATA / "membership_intervals.parquet")
    if intervals[["ticker", "start"]].isna().any().any():
        raise ValueError("null membership keys")
    if (intervals.end.notna() & (intervals.end <= intervals.start)).any():
        raise ValueError("invalid membership interval")
    frames = []
    for pos in positions:
        signal = sessions[pos]
        active = intervals.loc[(intervals.start <= signal) &
                               (intervals.end.isna() | (signal < intervals.end)), ["ticker"]].copy()
        if active.empty or active.ticker.duplicated().any():
            raise ValueError("missing or overlapping active membership")
        for name, offset in (("signal_date", 0), ("lag21_date", -21),
                             ("lag252_date", -252), ("next_session", 1)):
            active[name] = sessions[pos + offset]
        frames.append(active)
    panel = pd.concat(frames, ignore_index=True)
    dates = sorted({sessions[p + offset].to_pydatetime()
                    for p in positions for offset in (0, -21, -252, 1)})
    prices = ds.dataset(DATA / "prices.parquet", format="parquet").to_table(
        columns=["ticker", "date", "adj_close", "open", "source"],
        filter=ds.field("date").isin(dates)).to_pandas()
    flags = pd.read_csv(DATA / "no_trade_days.csv", parse_dates=["date"])
    if prices[["ticker", "date"]].isna().any().any() or prices.duplicated(["ticker", "date"]).any():
        raise ValueError("null or duplicate price keys")
    if flags.duplicated(["ticker", "date"]).any():
        raise ValueError("duplicate vendor no-trade keys")
    for column in ("open", "adj_close"):
        if not pd.api.types.is_numeric_dtype(prices[column]) or pd.api.types.is_bool_dtype(prices[column]):
            raise ValueError("unexpected source price type")
    for key, date_column, value_column in (
        ("signal", "signal_date", "adj_close"),
        ("lag21", "lag21_date", "adj_close"),
        ("lag252", "lag252_date", "adj_close"),
        ("next", "next_session", "open"),
    ):
        selected = prices[["ticker", "date", value_column, "source"]].rename(columns={
            "date": date_column, value_column: f"{key}_value", "source": f"{key}_source"})
        selected[f"{key}_row_present"] = True
        panel = panel.merge(selected, on=["ticker", date_column], how="left", validate="many_to_one")
        panel[f"{key}_row_present"] = panel[f"{key}_row_present"].eq(True)
        values = panel[f"{key}_value"]
        valid = np.isfinite(values) & (values > 0)
        panel[f"{key}_valid"] = valid
        panel[f"{key}_status"] = np.select(
            [~panel[f"{key}_row_present"], values.isna(), ~np.isfinite(values), values <= 0],
            ["absent_row", "missing_value", "nonfinite_value", "nonpositive_value"],
            default="positive_finite")
        flagged = flags[["ticker", "date"]].rename(columns={"date": date_column})
        flagged[f"{key}_vendor_no_trade_flag"] = True
        panel = panel.merge(flagged, on=["ticker", date_column], how="left", validate="many_to_one")
        panel[f"{key}_vendor_no_trade_flag"] = panel[f"{key}_vendor_no_trade_flag"].eq(True)
    panel["endpoints_valid"] = panel[["signal_valid", "lag21_valid", "lag252_valid"]].all(axis=1)
    opens = panel.loc[~panel.next_valid, [
        "ticker", "signal_date", "next_session", "next_row_present", "next_status",
        "next_source", "next_vendor_no_trade_flag"]].copy()
    opens = opens.rename(columns={"next_status": "gap_reason", "next_source": "source",
                                  "next_row_present": "price_row_present",
                                  "next_vendor_no_trade_flag": "vendor_no_trade_flag"})
    columns = ["ticker", "signal_date", "lag21_date", "lag252_date"]
    for key in ("signal", "lag21", "lag252"):
        columns += [f"{key}_status", f"{key}_source", f"{key}_vendor_no_trade_flag"]
    endpoints = panel.loc[~panel.endpoints_valid, columns].copy()
    endpoints["missing_endpoint_count"] = (~panel.loc[~panel.endpoints_valid,
        ["signal_valid", "lag21_valid", "lag252_valid"]]).sum(axis=1)
    baseline = json.loads(BASELINE.read_text())["audit"]
    years = []
    for year, group in panel.groupby(panel.signal_date.dt.year, sort=True):
        entry = {"year": int(year), "member_signal_pairs": len(group),
                 "missing_open_pairs": int((~group.next_valid).sum()),
                 "missing_endpoint_pairs": int((~group.endpoints_valid).sum()),
                 "missing_endpoint_observations": int((~group[["signal_valid", "lag21_valid", "lag252_valid"]]).sum().sum())}
        old = next(x for x in baseline["years"] if x["year"] == year)
        if (entry["member_signal_pairs"] != old["member_signal_pairs"] or
                entry["missing_open_pairs"] != old["member_signal_pairs"] - old["next_open_positive"] or
                entry["missing_endpoint_pairs"] != old["member_signal_pairs"] - old["three_price_endpoints_valid"]):
            raise ValueError(f"baseline year mismatch: {year}")
        years.append(entry)
    if (len(panel), len(opens), len(endpoints)) != (126559, 5383, 659):
        raise ValueError("baseline total mismatch")
    if verify_inputs(DATA) != inputs or sha(BASELINE) != BASELINE_SHA:
        raise ValueError("inputs changed during read")
    schedule_text = "".join(f"{day.date()}|{op.isoformat()}|{close.isoformat()}\n"
                            for day, op, close in zip(schedule.index, schedule.open, schedule.close))
    receipt = {"status": "NOT_ADMITTED_DATA_INVENTORY_ONLY", "source_sha256": inputs,
               "baseline_sha256": BASELINE_SHA, "baseline_counts_match_all_years": True,
               "member_signal_pairs": len(panel), "decision_months": len(positions),
               "missing_open_pairs": len(opens), "missing_endpoint_pairs": len(endpoints),
               "missing_endpoint_observations": int(endpoints.missing_endpoint_count.sum()),
               "calendar": {"name": "XNYS", "version": "4.13.2", "start": "2004-01-01",
                            "end": "2026-01-05", "sha256": hashlib.sha256(schedule_text.encode()).hexdigest()},
               "by_year": years,
               "runtime": {"python": sys.version.split()[0], "pandas": pd.__version__,
                           "numpy": np.__version__, "pyarrow": importlib.metadata.version("pyarrow")},
               "limitations": ["Source ticker strings are not permanent security IDs.",
                   "Missing opens may reflect legitimate no-trade or corporate-action events.",
                   "Future open coverage must not determine signal-time eligibility.",
                   "Positive prices do not verify historical price basis, availability or executable fills.",
                   "Endpoint gaps count member/signal pairs; multiple endpoints may be absent in one pair.",
                   "No source values were filled and no factor, return or account was calculated."]}
    return (opens.sort_values(["signal_date", "ticker"]).reset_index(drop=True),
            endpoints.sort_values(["signal_date", "ticker"]).reset_index(drop=True), receipt)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--receipt", type=Path, default=HERE / "gap_inventory_receipt.json")
    args = parser.parse_args()
    code_hash = sha(Path(__file__))
    helper = ROOT / "sp500_admission_preflight.py"
    helper_hash = sha(helper)
    opens, endpoints, receipt = build_inventory()
    if sha(Path(__file__)) != code_hash or sha(helper) != helper_hash:
        raise ValueError("code changed during run")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for name, frame in (("missing_open_pairs.csv", opens), ("missing_endpoint_pairs.csv", endpoints)):
        path = args.output_dir / name
        payload = frame.to_csv(index=False, date_format="%Y-%m-%d", lineterminator="\n").encode()
        if path.exists() and path.read_bytes() != payload:
            raise FileExistsError(f"refusing to replace differing inventory: {path}")
        path.write_bytes(payload)
        outputs[name] = {"path": str(path.relative_to(ROOT)), "rows": len(frame), "bytes": len(payload), "sha256": sha(path)}
    receipt.update({"script_sha256": code_hash, "helper_sha256": helper_hash, "outputs": outputs})
    payload = json.dumps(receipt, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.receipt.exists() and args.receipt.read_text() != payload:
        raise FileExistsError(f"refusing to replace differing receipt: {args.receipt}")
    args.receipt.write_text(payload)
    print(json.dumps({"receipt": str(args.receipt), "outputs": outputs}, indent=2))


if __name__ == "__main__":
    main()
