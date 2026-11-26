"""Prepare time-admitted filing reaction endpoints without computing returns."""

import json
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd


def choose_event(schedule, closes, date, windows):
    cutoff = schedule.at[date, "close"]
    earliest = cutoff - pd.Timedelta(days=90)
    complete = [w for w in windows if earliest <= w[1] <= w[0] <= cutoff]
    if not complete:
        return None
    end, known, accession, reported, cik = max(complete, key=lambda w: (w[1], w[2]))
    i = closes.get_loc(end)
    dates = schedule.index[i - 3 : i + 1]
    return {
        "decision": date.date().isoformat(),
        "sessions": [d.date().isoformat() for d in dates],
        "window_close_utc": end.isoformat(),
        "known_at": known.isoformat(),
        "accession": accession,
        "report_date": reported,
        "issuer_cik": cik,
    }


def event_manifest(study, reference, sha, save, output, *, connect_successors=False):
    from preflight_item202 import event_windows

    prior = study / "high52_momentum_native_20261106_v1/protocol.json"
    archive = study / "quarterly_earnings_inputs_20261105_v1/readiness_summary_v2.json"
    provenance = json.loads(archive.read_text())["sources"]
    submissions = {Path(path).parent.name: Path(path) for path in provenance if path.endswith("/submissions.json")}
    issuer_members = json.loads(prior.read_text())["issuer_members"]
    identities = {f"{names[0]}.US": cik for cik, names in issuer_members.items() if len(names) == 1}
    assert reference.columns.isin(identities).all()
    schedule = xcals.get_calendar("XNYS", start="2020-01-01", end="2026-10-01").schedule.loc["2022-10-01":"2026-09-30"]
    closes = pd.DatetimeIndex(schedule.close)
    cutoff_times = schedule.close.reindex(reference.index)
    assert cutoff_times.notna().all()
    inputs = {str(archive): sha(archive), str(prior): sha(prior)}
    successor_windows = {}
    if connect_successors:
        lifecycle = study / "broad_security_lifecycle_20261105_v1"
        events_path = lifecycle / "lifecycle_events.json"
        receipts_path = lifecycle / "successor_capture.json"
        inputs.update({str(path): sha(path) for path in (events_path, receipts_path)})
        events = json.loads(events_path.read_text())["events"]
        receipts = json.loads(receipts_path.read_text())["results"]
        for event in events:
            if event["kind"] != "HOLDING_COMPANY_SUCCESSION":
                continue
            ticker = event["symbol"]
            symbol = f"{ticker}.US"
            terms = event["consideration"]
            assert identities[symbol] == event["historical_issuer_cik"]
            assert terms["fixed_cash_usd_per_share"] is None and terms["contingent_rights"] == []
            assert terms["stock"]["shares_per_old_share"] == "1" and terms["stock"]["symbol_at_event"] == ticker
            original = event["source"]
            assert sha(Path(original["file"])) == original["sha256"]
            new_cik = event["new_issuer_cik"]
            (receipt,) = (
                r for r in receipts if r["expected_cik"] == new_cik and r["file"].endswith("/submissions.json")
            )
            assert receipt["status"] == "CAPTURED_IDENTITY_MATCH" and receipt["response_cik"] == new_cik
            path = Path(receipt["file"])
            inputs.update({original["file"]: original["sha256"], str(path): receipt["sha256"]})
            new_windows = event_windows(path, {str(path): receipt["sha256"]}, closes)
            effective = schedule.at[pd.Timestamp(event["effective_date"]), "open"]
            successor_windows[symbol] = (effective, new_cik, new_windows)
    chosen = {}
    for symbol in reference:
        submission = submissions[identities[symbol]]
        windows = [(*w, identities[symbol]) for w in event_windows(submission, provenance, closes)]
        if symbol in successor_windows:
            effective, new_cik, new_windows = successor_windows[symbol]
            windows = [w for w in windows if w[1] < effective]
            windows += [(*w, new_cik) for w in new_windows if w[1] >= effective]
        for date in cutoff_times.index:
            if pd.isna(reference.at[date, symbol]):
                continue
            event = choose_event(schedule, closes, date, windows)
            if event:
                chosen.setdefault(symbol, []).append(event)
    save(output, chosen)
    return chosen, {**inputs, str(output): sha(output)}


def window_panels(close, benchmark, reference, manifest):
    names = ("close", "event_stock_start", "event_benchmark_start", "event_benchmark_end")
    out = {name: pd.DataFrame(np.nan, index=reference.index, columns=reference.columns) for name in names}
    for symbol, events in manifest.items():
        for event in events:
            dates = pd.DatetimeIndex(event["sessions"])
            stock = close[symbol].reindex(dates)
            market = benchmark.reindex(dates)
            if not (
                np.isfinite(stock).all() and stock.gt(0).all() and np.isfinite(market).all() and market.gt(0).all()
            ):
                continue
            values = stock.iloc[-1], stock.iloc[0], market.iloc[0], market.iloc[-1]
            for name, value in zip(names, values, strict=True):
                out[name].at[event["decision"], symbol] = value
    return out


def compute_filing_scores(registry, close, benchmark, reference, manifest):
    """Compute the exact admitted candidate and its 12–1 control on a common mask."""
    from src.quantlib.combination import combine_factors

    event = registry.compute("core_filing_response_excess_return", window_panels(close, benchmark, reference, manifest))
    momentum = (
        registry.compute(
            "core_momentum_252_21",
            {"close": close, "cash_dividend": close * 0, "split_ratio": close * 0 + 1},
        )
        .reindex_like(reference)
        .where(reference.notna())
    )
    ranks = {"m12": momentum.rank(axis=1, pct=True), "filing": event.rank(axis=1, pct=True)}
    return momentum, event, combine_factors(ranks, method="equal", standardize=False).composite
