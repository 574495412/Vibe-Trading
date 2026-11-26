"""Prepare a dated two-arm signal snapshot from audited candidate price and SEC archives."""

import argparse
from pathlib import Path
import sys

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from filing_response import choose_event, compute_filing_scores
from preflight_forward_sources import ANCHOR, LIFECYCLE, OHLC, quote_frame, verify_capture
from preflight_item202 import event_windows
from run_native import HERE, PRIOR, ROOT, read, save, sha

# The frozen historical mask excludes these common shares after their legal
# succession. A complete price series alone does not restore eligibility.
SUCCESSION_EXCLUSIONS = {"BLK.US", "XOM.US"}
ADJUSTED_OVERLAP_TOLERANCE = 0.0005
FROZEN_PREFIX_RETURN_TOLERANCE = 0.000001


def verify(path, expected):
    if sha(path) != expected:
        raise ValueError(f"sealed source changed: {path}")


def extend_adjusted(previous, current, through):
    """Preserve prior values and continue from the last frozen observation."""
    observed = current.loc[:through].reindex_like(previous)
    if not previous.notna().equals(observed.notna()):
        raise ValueError("adjusted-price availability changed within the frozen prefix")
    relative = (observed / previous - 1).abs().to_numpy()
    finite = relative[np.isfinite(relative)]
    maximum = float(finite.max(initial=0.0))
    if maximum > FROZEN_PREFIX_RETURN_TOLERANCE:
        raise ValueError(f"adjusted-price revision exceeds the frozen-prefix tolerance: {maximum}")
    anchors = previous.ffill().iloc[-1].div(observed.ffill().iloc[-1])
    new = current.loc[current.index > through].mul(anchors)
    if not new.notna().equals(current.loc[current.index > through].notna()):
        raise ValueError("cannot extend an adjusted series without a frozen basis")
    return pd.concat([previous, new]), {"nonexact_cells": int((finite > 0).sum()), "max_relative_difference": maximum}


def continue_snapshot(folder, bars, panel, spy, session):
    manifest_path = folder / "snapshot_preflight.json"
    manifest = read(manifest_path)
    through = pd.Timestamp(manifest["decision_session"])
    if through > session or through <= ANCHOR:
        raise ValueError("frozen prefix is outside the append window")
    for name, expected in manifest["outputs"].items():
        verify(folder / name, expected)
    previous_bars = pd.read_csv(
        folder / "candidate_bars.csv", index_col=["symbol", "date"], parse_dates=["date"], float_precision="round_trip",
    ).sort_index()
    if previous_bars.index.get_level_values("date").max() != through:
        raise ValueError("frozen quote prefix has a different coverage date")
    overlap = bars.loc[bars.index.get_level_values("date") <= through].sort_index()
    if not previous_bars.equals(overlap):
        raise ValueError("nominal OHLCV changed within the frozen prefix")
    old_panel = pd.read_csv(folder / "total_return.csv", index_col=0, parse_dates=True, float_precision="round_trip")
    old_spy = pd.read_csv(folder / "spy.csv", index_col=0, parse_dates=True, float_precision="round_trip").total_return
    if not old_panel.columns.equals(panel.columns):
        raise ValueError("frozen adjusted prefix has a different cohort")
    panel, stock_audit = extend_adjusted(old_panel, panel, through)
    spy, market_audit = extend_adjusted(old_spy.to_frame(), spy.to_frame(name="total_return"), through)
    bars = pd.concat([previous_bars, bars.loc[bars.index.get_level_values("date") > through]]).sort_index()
    return bars, panel, spy.total_return, {
        "receipt": str(manifest_path.resolve()),
        "receipt_sha256": sha(manifest_path),
        "frozen_through": str(through.date()),
        "nominal_rows_unchanged": len(overlap),
        "stock_adjusted_overlap": stock_audit,
        "benchmark_adjusted_overlap": market_audit,
        "relative_tolerance": FROZEN_PREFIX_RETURN_TOLERANCE,
    }


def quotes(chart, symbol, sessions):
    path = Path(chart["path"])
    verify(path, chart["receipt"]["sha256"])
    if chart["missing_sessions"] or chart["quote_meta"]["currency"] != "USD":
        raise ValueError(f"missing valid USD quotes: {symbol}")
    expected_scales = dict.fromkeys(OHLC, 1.0)
    if symbol == "CTVA":
        # The legal distribution is 1 VYLR share. The vendor's 6.665 is
        # solely the factor needed to reconstruct pre-distribution quote units.
        factors = chart["vendor_action_leads"]["splits"]
        if len(factors) != 1 or factors[0]["session"] != "2026-10-01" or factors[0]["splitRatio"] != "6665:1000":
            raise ValueError("Corteva vendor scale differs from the reviewed distribution")
        expected_scales = dict.fromkeys(OHLC, 1 / 6.665)
    elif chart.get("vendor_action_leads", {}).get("splits"):
        raise ValueError(f"unreviewed provider quote unit change: {symbol}")
    for field, reference in expected_scales.items():
        overlap = chart["quote_overlap"][field]
        if overlap["observations"] != 10 or abs(overlap["scale"] - reference) > 1e-6 or overlap["relative_spread"] > 1e-6:
            raise ValueError(f"raw quote overlap does not match frozen nominal units: {symbol} {field}")
    adjusted = chart["total_return_overlap"]
    if adjusted["observations"] != 10 or adjusted["relative_spread"] > ADJUSTED_OVERLAP_TOLERANCE:
        raise ValueError(f"adjusted price overlap exceeds tolerance: {symbol}")
    payload = read(path)["chart"]["result"][0]
    series = quote_frame(payload)
    window = series.loc[sessions]
    ratio = window.adjusted_close / series.at[ANCHOR, "adjusted_close"]
    if not (np.isfinite(ratio).all() and ratio.gt(0).all()):
        raise ValueError(f"adjusted close cannot be extended: {symbol}")
    return window[OHLC + ["volume"]], ratio


def checked_filing_windows(record, provenance, closes, cutoff):
    path = Path(record["path"])
    verify(path, record["receipt"]["sha256"])
    files = {str(path): record["receipt"]["sha256"]}
    receipts = {row["path"]: row for row in record.get("shard_receipts", ())}
    earliest = (cutoff - pd.Timedelta(days=90)).date().isoformat()
    for shard in read(path)["filings"]["files"]:
        if shard["filingTo"] >= earliest and shard["filingFrom"] <= cutoff.date().isoformat():
            local = path.parent / shard["name"]
            receipt = receipts.get(str(local))
            if receipt:
                if receipt != verify_capture(local):
                    raise ValueError(f"SEC shard receipt changed: {local}")
                files[str(local)] = receipt["sha256"]
            elif str(local) in provenance:
                files[str(local)] = provenance[str(local)]
            else:
                raise ValueError(f"missing SEC shard covering the lookback: {local}")
    return event_windows(path, files, closes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gaps", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bars-only", action="store_true")
    parser.add_argument("--previous", type=Path, help="Preserve the normalized prices from this prior snapshot")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(ROOT / "agent"))
    from src.factors.registry import Registry

    review = read(args.gaps)
    inventory_path = Path(review["input_inventory"])
    verify(inventory_path, review["input_inventory_sha256"])
    verify(LIFECYCLE, review["lifecycle_sha256"])
    inventory = read(inventory_path)
    decision = pd.Timestamp(review["session_cutoff"])
    schedule = xcals.get_calendar("XNYS", start="2026-07-01", end=decision + pd.Timedelta(days=10)).schedule
    sessions = schedule.loc[ANCHOR + pd.Timedelta(days=1):decision].index
    closes = pd.DatetimeIndex(schedule.close)
    cutoff = schedule.at[decision, "close"]
    next_session = schedule.index[schedule.index.get_loc(decision) + 1]
    opening = schedule.at[next_session, "open"]
    if not args.bars_only and next_session.month == decision.month:
        raise ValueError("signal must be for a completed calendar month")
    old = PRIOR / "inputs/US/total_return.csv"
    verify(old, read(PRIOR / "prepared.json")["input_hashes"][str(old)])
    historical = pd.read_csv(old, index_col=0, parse_dates=True)
    market = HERE.parent / "source_strategy_rd_20261106_v1"
    (benchmark,) = (row for row in read(market / "prepared.json")["prices"] if row["symbol"] == "SPY.US")
    market_path = Path(benchmark["path"])
    verify(market_path, benchmark["sha256"])
    spy = pd.read_csv(market_path, index_col=0, parse_dates=True).total_return.loc[:ANCHOR]
    successor_events = read(LIFECYCLE)["events"]
    excluded_successors = {
        f"{row['symbol']}.US" for row in successor_events
        if row["kind"] == "HOLDING_COMPANY_SUCCESSION" and row["effective_date"] <= str(decision.date())
    }
    if excluded_successors != SUCCESSION_EXCLUSIONS:
        raise ValueError("successor list differs from the frozen signal eligibility policy")

    dated_returns = {}
    raw_quotes = {}
    events = {}
    price_capture_times = []
    filing_capture_times = []
    basis = HERE.parent / "quarterly_earnings_inputs_20261105_v1/readiness_summary_v2.json"
    provenance = read(basis)["sources"]
    terminal = review["gap_review"]
    for ticker, record in inventory["evidence"].items():
        symbol = f"{ticker}.US"
        if ticker in terminal:
            if "old_common_terminated" not in terminal[ticker]:
                raise ValueError(f"unexplained active price gap: {symbol}")
            continue
        raw, adjusted = quotes(record["chart"], ticker, sessions)
        raw_quotes[symbol] = raw
        price_capture_times.append(pd.Timestamp(record["chart"]["receipt"]["captured_at_utc"]))
        if ticker == "SPY":
            spy = pd.concat([spy, adjusted * spy.at[ANCHOR]])
            continue
        dated_returns[symbol] = adjusted * historical.at[ANCHOR, symbol]
        filing_capture_times.extend(
            pd.Timestamp(receipt["captured_at_utc"])
            for receipt in [record["sec"]["receipt"], *record["sec"].get("shard_receipts", ())]
        )
        if not args.bars_only and symbol not in SUCCESSION_EXCLUSIONS:
            windows = checked_filing_windows(record["sec"], provenance, closes, cutoff)
            picked = choose_event(schedule, closes, decision, [(*window, record["cik"]) for window in windows])
            if picked is not None:
                events[symbol] = [picked]

    extension = pd.DataFrame(dated_returns, index=sessions).reindex(columns=historical.columns)
    panel = pd.concat([historical, extension])
    if not panel.index.is_monotonic_increasing or not panel.index.is_unique:
        raise ValueError("forward price extension overwrote historical rows")
    bars = pd.concat(raw_quotes, names=["symbol", "date"]).sort_index()
    prefix = None
    if args.previous:
        bars, panel, spy, prefix = continue_snapshot(args.previous.resolve(), bars, panel, spy, decision)
    inputs = {"total_return.csv": panel, "spy.csv": spy.rename("total_return"), "candidate_bars.csv": bars}
    stats = {}
    complete = panel.tail(253).notna().all() & panel.tail(253).gt(0).all()
    complete.loc[list(SUCCESSION_EXCLUSIONS)] = False
    if not args.bars_only:
        reference = pd.DataFrame([complete.astype(float).where(complete)], index=[decision])
        events = {symbol: rows for symbol, rows in events.items() if complete[symbol]}
        momentum, response, overlay = compute_filing_scores(Registry(), panel, spy, reference, events)
        if not momentum.notna().equals(overlay.notna()) or not momentum.notna().equals(reference.notna()):
            raise ValueError("factor arms do not have the same eligible universe")
        inputs.update({"momentum.csv": momentum, "filing_response.csv": response, "overlay.csv": overlay})
        stats = {"eligible": int(complete.sum()), "filing_windows": len(events), "filing_scores": int(response.notna().sum().sum())}
    for name, frame in inputs.items():
        frame.to_csv(args.output / name)
    save(args.output / "filing_windows.json", events)
    save(args.output / "snapshot_preflight.json", {
        "kind": "bars" if args.bars_only else "signal",
        "decision_session": str(decision.date()),
        "decision_close_utc": cutoff.isoformat(),
        "historical_anchor": str(ANCHOR.date()),
        "frozen_prefix": prefix,
        "price_archive": {str(args.gaps.resolve()): sha(args.gaps), str(inventory_path): sha(inventory_path)},
        "sealed_filing_shard_archive": {str(basis): sha(basis)},
        "adjusted_overlap_relative_tolerance": ADJUSTED_OVERLAP_TOLERANCE,
        **stats,
        "excluded_successors": sorted(SUCCESSION_EXCLUSIONS),
        "latest_price_capture_utc": max(price_capture_times).isoformat(),
        "latest_filing_capture_utc": max(filing_capture_times).isoformat() if filing_capture_times else None,
        "captured_in_decision_window": not args.bars_only and max([*price_capture_times, *filing_capture_times]) < opening,
        "capture_sha256": inventory.get("capture_sha256"),
        "gap_review": str(args.gaps.resolve()),
        "forward_executable": False,
        "outputs": {name: sha(args.output / name) for name in [*inputs, "filing_windows.json"]},
    })


if __name__ == "__main__":
    main()
