"""Conditional funding sensitivity from captured events, not a settled cash ledger."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

MAX_GAP = pd.Timedelta(hours=8, seconds=1)


def captured_funding(frame, entry, exit_at, entry_price, initial_notional, direction):
    """Compute observed-event cashflow only if the capture brackets this interval."""
    if (frame is None or not frame.index.is_monotonic_increasing or not frame.index.is_unique
            or not {"funding_rate", "mark"}.issubset(frame.columns)):
        return None
    surrounding = frame.loc[(frame.index >= entry - MAX_GAP) & (frame.index <= exit_at + MAX_GAP)]
    before = surrounding[surrounding.index <= entry]
    after = surrounding[surrounding.index > exit_at]
    if before.empty or after.empty:
        return None
    window = surrounding.loc[before.index[-1]:after.index[0]]
    if len(window) < 3 or (window.index[1:] - window.index[:-1] > MAX_GAP).any():
        return None
    if not np.isfinite(window[["funding_rate", "mark"]].to_numpy()).all() or (window.mark <= 0).any():
        return None
    inside = window[(window.index > entry) & (window.index <= exit_at)]
    if inside.empty:
        return None
    return float(-direction * (initial_notional / entry_price) * (inside.funding_rate * inside.mark).sum())


def load_funding(symbol, raw, exact):
    page_files = sorted(raw.glob(f"{symbol}_page*.json"))
    if page_files:
        report_path = raw.parent / f"reports_{symbol}.json"
        report = json.loads(report_path.read_text())
        if not report.get("collection_complete") or report.get("pages") != len(page_files):
            return None, []
        rows = []
        for page in page_files:
            doc = json.loads(page.read_text())
            for content in doc["response"]["content"]:
                if content.get("type") == "text":
                    rows.extend(json.loads(content["text"])["result"])
        if len(rows) != report["records"] or any(x.get("symbol") != symbol for x in rows):
            return None, []
        frame = pd.DataFrame({"funding_rate": [float(x["fundingRate"]) for x in rows],
                              "mark": [float(x["markPrice"]) for x in rows]},
                             index=pd.to_datetime([int(x["fundingTime"]) for x in rows], unit="ms", utc=True))
        paths = [report_path, *page_files]
    else:
        path = exact / f"{symbol}_exact.parquet"
        if not path.exists():
            return None, []
        frame = pd.read_parquet(path)
        paths = [path]
    if not isinstance(frame.index, pd.DatetimeIndex) or str(frame.index.tz) != "UTC":
        return None, []
    return frame.sort_index(), [{"path": str(p.resolve()), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                                for p in paths]


def apply_funding(events, legs, data):
    totals = {}
    for (factor, decision), group in legs.groupby(["factor_id", "decision_utc"]):
        values = []
        for row in group.itertuples():
            if pd.isna(row.entry_open_proxy):
                values.append(None)
                continue
            values.append(captured_funding(data.get(row.symbol), pd.Timestamp(row.entry_at_utc),
                                           pd.Timestamp(row.exit_at_utc), row.entry_open_proxy,
                                           row.initial_notional, row.direction))
        totals[(factor, decision)] = sum(values) if all(v is not None for v in values) else None
    output = events.copy()
    funding, combined, status = [], [], []
    for row in events.itertuples():
        value = totals.get((row.factor_id, row.decision_utc))
        if row.status != "fee_only_funding_unknown" or value is None:
            funding.append(None); combined.append(None); status.append("unknown_price_signal_or_funding")
        else:
            funding.append(value); combined.append(row.price_pnl_after_model_fees_excluding_funding + value)
            status.append("observed_event_funding_model_not_certified")
    output["observed_funding_model"] = funding
    output["model_after_costs_and_observed_funding"] = combined
    output["funding_status"] = status
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--exact", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    legs = pd.read_csv(args.results / "fee_only_legs.csv")
    events = pd.read_csv(args.results / "fee_only_events.csv")
    data, sources = {}, {}
    for symbol in sorted(legs.symbol.unique()):
        data[symbol], sources[symbol] = load_funding(symbol, args.raw, args.exact)
    adjusted = apply_funding(events, legs, data)
    adjusted.to_csv(args.results / "funding_sensitivity_events.csv", index=False)
    receipt = {"schema": "conditional-observed-funding-sensitivity.v1", "sources": sources,
               "events_sha256": hashlib.sha256((args.results / "funding_sensitivity_events.csv").read_bytes()).hexdigest(),
               "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               "note": "Observed captured rates and marks, with 8h maximum gap and boundary bracketing; this does not certify expected settlement clocks, payable funding, fills or continuous NAV. Missing stays unknown."}
    (args.results / "funding_sensitivity_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
