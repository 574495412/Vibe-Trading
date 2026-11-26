"""Compare sealed candidate inputs to the last admitted sessions, without running a strategy."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from run_native import HERE, PRIOR, read, save, sha

STUDY = HERE.parent / "broad_universe_source_audit_20261105_v1"
LIFECYCLE = HERE.parent / "broad_security_lifecycle_20261105_v1/lifecycle_events.json"
ANCHOR = pd.Timestamp("2026-09-30")
OHLC = ["open", "high", "low", "close"]
ALIAS = {"ABC": "COR", "FLT": "CPAY", "PKI": "RVTY"}


def documented_legacy_renames(through):
    plan = read(STUDY / "alias_price_capture_plan.json")
    proof = STUDY / "identity_exception_capture.json"
    if sha(proof) != plan["source_evidence_sha256"]:
        raise ValueError("legacy rename source evidence changed")
    sources = read(proof)["sources"]
    return {
        label: {
            "symbol": label, "new_ticker": change["symbol"], "historical_issuer_cik": change["cik"],
            "source": {
                **sources[change["source"]],
                "file": str(STUDY / "identity_exception_sources" / f"{change['source']}.html"),
            },
        }
        for label, change in plan["aliases"].items()
        if change["effective_open_ny"][:10] <= through
    }


def verify_capture(path):
    receipt_path = path.with_suffix(".receipt.json")
    if not receipt_path.exists():
        receipt_path = path.with_suffix(".json.receipt.json")
    receipt = read(receipt_path)
    if sha(path) != receipt["sha256"]:
        raise ValueError(f"raw capture differs from receipt: {path}")
    return receipt


def quote_frame(payload):
    dates = pd.to_datetime(payload["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None)
    raw = pd.DataFrame(payload["indicators"]["quote"][0], index=dates.normalize(), dtype=float)
    raw["adjusted_close"] = payload["indicators"]["adjclose"][0]["adjclose"]
    if raw.index.has_duplicates:
        raise ValueError("duplicate quote sessions")
    return raw


def chart_inventory(path, baseline, expected, overlap, cutoff):
    receipt = verify_capture(path)
    observed = {"path": str(path), "receipt": receipt}
    if receipt["http_status"] != 200:
        return {**observed, "missing_sessions": list(expected.strftime("%Y-%m-%d"))}
    chart = read(path)["chart"]
    if chart["error"] or not chart["result"]:
        return {**observed, "missing_sessions": list(expected.strftime("%Y-%m-%d")), "chart_error": chart["error"]}
    payload = chart["result"][0]
    meta = payload["meta"]
    if not payload.get("timestamp"):
        return {**observed, "missing_sessions": list(expected.strftime("%Y-%m-%d")), "chart_has_no_bars": True}
    raw = quote_frame(payload)
    adj = raw.adjusted_close
    prices = raw[OHLC]
    valid = np.isfinite(prices).all(axis=1) & prices.gt(0).all(axis=1)
    valid &= prices["high"].ge(prices[["open", "low", "close"]].max(axis=1))
    valid &= prices["low"].le(prices[["open", "high", "close"]].min(axis=1))
    valid &= np.isfinite(adj) & adj.gt(0) & raw.volume.gt(0)
    missing = expected.difference(raw.index[valid])
    if pd.Timestamp(receipt["captured_at_utc"]) < cutoff:
        raise ValueError(f"quote snapshot precedes the last requested close: {path}")

    def compare(series, reference):
        ratio = series.reindex(overlap).div(reference.reindex(overlap)).replace([np.inf, -np.inf], np.nan).dropna()
        if ratio.empty:
            return None
        return {
            "observations": len(ratio),
            "scale": float(ratio.median()),
            "relative_spread": float(ratio.max() / ratio.min() - 1),
        }

    events = {}
    for kind, rows in payload.get("events", {}).items():
        for event in rows.values():
            session = pd.to_datetime(event["date"], unit="s", utc=True).tz_convert("America/New_York").date().isoformat()
            if ANCHOR.date().isoformat() < session:
                events.setdefault(kind, []).append({"session": session, **event})
    return {
        **observed,
        "quote_meta": {key: meta.get(key) for key in ("symbol", "currency", "exchangeName", "exchangeTimezoneName")},
        "missing_sessions": list(missing.strftime("%Y-%m-%d")),
        "quote_overlap": {field: compare(prices[field], baseline[field]) for field in OHLC},
        "total_return_overlap": compare(adj, baseline.total_return),
        "vendor_action_leads": events,
    }


def submission_inventory(path, expected_cik, cutoff):
    receipt = verify_capture(path)
    payload = read(path)
    if str(payload["cik"]).zfill(10) != expected_cik or receipt["http_status"] != 200:
        raise ValueError(f"submission identity is inconsistent: {path}")
    if pd.Timestamp(receipt["captured_at_utc"]) < cutoff:
        raise ValueError(f"filing snapshot predates the coverage cutoff: {path}")
    recent = pd.DataFrame(payload["filings"]["recent"])
    accepted = pd.to_datetime(recent.acceptanceDateTime, utc=True, errors="coerce")
    scope = accepted.gt(pd.Timestamp("2026-09-30T20:00Z")) & accepted.le(cutoff)
    filings = recent.loc[scope & recent.form.isin(["8-K", "8-K/A", "25", "25-NSE", "15-12B"]),
                         ["accessionNumber", "form", "acceptanceDateTime", "reportDate", "items"]]
    return {
        "path": str(path),
        "receipt": receipt,
        "current_tickers": payload["tickers"],
        "filings": filings.to_dict(orient="records"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", default="2026-10-30")
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--benchmark-capture", type=Path)
    sources.add_argument("--capture-dir", type=Path)
    parser.add_argument("--alias-captures", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)

    schedule = xcals.get_calendar("XNYS", start="2026-09-01", end="2027-01-31").schedule
    through = pd.Timestamp(args.through)
    expected = schedule.loc[ANCHOR + pd.Timedelta(days=1):through].index
    if expected.empty or expected[-1] != through:
        raise ValueError("coverage cutoff must be a session after the historical anchor")
    cutoff = schedule.at[through, "close"]
    overlap = schedule.loc[:ANCHOR].index[-10:]
    identities = {
        names[0]: cik for cik, names in read(PRIOR / "protocol.json")["issuer_members"].items() if len(names) == 1
    }
    folder = PRIOR / "inputs/US/prices"
    baseline_hashes = read(PRIOR / "prepared.json")["input_hashes"]
    market = HERE.parent / "source_strategy_rd_20261106_v1"
    (benchmark,) = (row for row in read(market / "prepared.json")["prices"] if row["symbol"] == "SPY.US")
    benchmark_path = market / "inputs/SPY.US.csv"
    if sha(benchmark_path) != benchmark["sha256"]:
        raise ValueError("historical benchmark input changed")
    benchmark_return = pd.read_csv(benchmark_path, index_col=0, parse_dates=True).total_return
    rename_events = {
        event["symbol"]: event
        for event in read(LIFECYCLE)["events"]
        if event["kind"] == "EXISTING_SHARE_TICKER_CHANGE" and event["effective_date"] <= args.through
    }
    rename_events.update(documented_legacy_renames(args.through))
    capture, plan = None, None
    if args.capture_dir:
        directory = args.capture_dir.resolve()
        capture = read(directory / "capture.json")
        plan = read(directory / "capture_plan.json")
        if (
            plan["pilot"]
            or plan["through"] != args.through
            or capture["plan_sha256"] != sha(directory / "capture_plan.json")
            or plan["lifecycle_sha256"] != sha(LIFECYCLE)
            or not capture["all_http_200"]
        ):
            raise ValueError("current capture is incomplete or changed")
        terminal = set(plan["terminal_original_symbols"])
        if set(capture["quotes"]) != (set(identities) - terminal) | {"SPY", "VYLR"}:
            raise ValueError("current capture has the wrong security set")
    result = {}
    for symbol, cik in sorted({**identities, "SPY": None}.items()):
        path = STUDY / "price_candidates" / f"{symbol}.json"
        if symbol in ALIAS:
            path = STUDY / "alias_price_candidates" / f"{symbol}__{ALIAS[symbol]}.json"
        rename = rename_events.get(symbol)
        if rename and args.alias_captures:
            replacement = args.alias_captures.resolve() / f"{symbol}__{rename['new_ticker']}.json"
            if replacement.is_file():
                source = rename["source"]
                if rename["historical_issuer_cik"] != cik or sha(Path(source["file"])) != source["sha256"]:
                    raise ValueError(f"alias evidence does not match frozen issuer: {symbol}")
                path = replacement
        if symbol == "SPY" and not capture:
            path = args.benchmark_capture.resolve()
        baseline_path = folder / f"{symbol}.US.csv"
        if sha(baseline_path) != baseline_hashes[str(baseline_path)]:
            raise ValueError(f"historical input changed: {baseline_path}")
        baseline = pd.read_csv(baseline_path, index_col=0, parse_dates=True)
        if symbol == "SPY":
            baseline["total_return"] = benchmark_return
        if capture and symbol in terminal:
            chart = {
                "missing_sessions": list(expected.strftime("%Y-%m-%d")),
                "not_refreshed_after_legal_termination": True,
            }
        else:
            if capture:
                raw_receipt = capture["quotes"][symbol]
                path = Path(raw_receipt["path"])
                if raw_receipt != verify_capture(path):
                    raise ValueError(f"current price receipt changed: {symbol}")
            chart = chart_inventory(path, baseline, expected, overlap, cutoff)
        if rename and (capture or path.name == f"{symbol}__{rename['new_ticker']}.json"):
            if chart.get("quote_meta", {}).get("symbol") != rename["new_ticker"]:
                raise ValueError(f"alias chart did not return expected ticker: {symbol}")
            source = rename["source"]
            if rename["historical_issuer_cik"] != cik or sha(Path(source["file"])) != source["sha256"]:
                raise ValueError(f"alias evidence does not match frozen issuer: {symbol}")
            chart["alias_evidence"] = source
        filings = None
        if cik:
            submission = STUDY / "sec_raw" / cik / "submissions.json"
            if capture:
                latest, *shards = capture["filings"][cik]
                submission = Path(latest["path"])
                if latest != verify_capture(submission):
                    raise ValueError(f"current filing receipt changed: {symbol}")
            filings = submission_inventory(submission, cik, cutoff)
            if capture:
                filings["shard_receipts"] = shards
        result[symbol] = {"cik": cik, "chart": chart, "sec": filings}
    counts = Counter()
    for record in result.values():
        chart = record["chart"]
        counts["complete_vendor_quote_window"] += not chart["missing_sessions"]
        counts["incomplete_vendor_quote_window"] += bool(chart["missing_sessions"])
        counts["sec_archives_checked"] += record["sec"] is not None
        counts["vendor_dividend_leads"] += len(chart.get("vendor_action_leads", {}).get("dividends", []))
        counts["vendor_split_leads"] += len(chart.get("vendor_action_leads", {}).get("splits", []))
    save(
        args.output,
        {
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "through": args.through,
            "capture_sha256": sha(args.capture_dir / "capture.json") if capture else None,
            "sessions": len(expected),
            "securities_including_benchmark": len(result),
            "counts": dict(counts),
            "admitted_for_execution": False,
            "evidence": result,
        },
    )
    print(dict(counts))


if __name__ == "__main__":
    main()
