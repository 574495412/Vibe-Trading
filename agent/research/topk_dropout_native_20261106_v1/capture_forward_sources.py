"""Capture public forward quote and EDGAR inputs using the repository's HTTP clients."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import sys

import exchange_calendars as xcals
import pandas as pd
from requests import RequestException

from preflight_forward_sources import ANCHOR, LIFECYCLE, documented_legacy_renames, verify_capture
from run_native import HERE, PRIOR, ROOT, read, save, sha


def capture(path, url, **kwargs):
    from backtest.loaders._http import throttled_get

    receipt_path = path.with_suffix(".receipt.json")
    if receipt_path.exists():
        receipt = read(receipt_path)
        if sha(path) != receipt["sha256"] or url != receipt["endpoint"]:
            raise ValueError(f"existing capture differs from plan: {path}")
        return receipt
    started = datetime.now(timezone.utc).isoformat()
    try:
        response = throttled_get(url, **kwargs)
        status = response.status_code
        body = response.content
        error = None
    except RequestException as exc:
        body = b""
        status = None
        error = type(exc).__name__
    with path.open("xb") as output:
        output.write(body)
    receipt = {
        "endpoint": url, "params": kwargs.get("params"), "path": str(path),
        "started_at_utc": started, "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "http_status": status, "sha256": sha(path), "error": error,
    }
    save(receipt_path, receipt)
    return receipt


def universe(through):
    cohort = {
        names[0]: cik for cik, names in read(PRIOR / "protocol.json")["issuer_members"].items() if len(names) == 1
    }
    terminal, aliases, successors = set(), {}, {}
    for event in read(LIFECYCLE)["events"]:
        ticker = event["symbol"]
        if ticker not in cohort or event["effective_date"] > through:
            continue
        if event["kind"] == "EXISTING_SHARE_TICKER_CHANGE":
            aliases[ticker] = event["new_ticker"]
        elif event["kind"] == "HOLDING_COMPANY_SUCCESSION":
            successors[ticker] = event["new_issuer_cik"]
        elif event["old_common_terminates"]:
            terminal.add(ticker)
    for ticker, rename in documented_legacy_renames(through).items():
        source = rename["source"]
        if rename["historical_issuer_cik"] != cohort[ticker] or sha(Path(source["file"])) != source["sha256"]:
            raise ValueError(f"legacy symbol does not match frozen issuer: {ticker}")
        aliases[ticker] = rename["new_ticker"]
    return cohort, terminal, aliases, successors


def quote_sources(root, through, symbols):
    from backtest.loaders import yahoo_client

    params = {
        "period1": int(pd.Timestamp("2026-09-10T00:00Z").timestamp()),
        "period2": int((pd.Timestamp(through, tz="UTC") + pd.Timedelta(days=1)).timestamp()),
        "interval": "1d", "events": "div,splits", "includeAdjustedClose": "true",
    }
    results = {}
    for ticker, symbol in sorted(symbols.items()):
        url = f"{yahoo_client._CHART_BASE}/{yahoo_client.map_symbol(symbol + '.US')}"
        results[ticker] = capture(
            root / f"{ticker}.json", url, host_key=yahoo_client.HOST_KEY,
            min_interval=yahoo_client._min_interval(), params=params,
        )
    return results


def filing_sources(root, issuers, through):
    from backtest.loaders import sec_edgar_client

    results = {}
    cutoff = (pd.Timestamp(through) - pd.Timedelta(days=90)).date().isoformat()
    for cik in sorted(issuers):
        folder = root / cik
        folder.mkdir(exist_ok=True)
        options = {
            "host_key": sec_edgar_client._HOST_KEY, "min_interval": sec_edgar_client._min_interval(),
            "headers": {"User-Agent": sec_edgar_client._user_agent(), "Accept": "application/json"},
        }
        path = folder / "submissions.json"
        main = capture(path, sec_edgar_client._SUBMISSIONS_URL.format(cik=cik), **options)
        results[cik] = [main]
        if main["http_status"] != 200:
            continue
        data = read(path)
        if str(data["cik"]).zfill(10) != cik:
            raise ValueError(f"SEC filing source returned another issuer: {cik}")
        for shard in data["filings"]["files"]:
            if shard["filingTo"] < cutoff or shard["filingFrom"] > through:
                continue
            filename = shard["name"]
            if filename != Path(filename).name or not filename.startswith(f"CIK{cik}-"):
                raise ValueError(f"SEC returned an unexpected archive shard: {filename}")
            results[cik].append(capture(folder / filename, f"https://data.sec.gov/submissions/{filename}", **options))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", required=True)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--pilot", action="store_true", help="Limit scope to a small source connectivity sample")
    parser.add_argument("--resume-from", type=Path, help="Reuse matching successful captures from a prior batch")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "agent"))
    through = pd.Timestamp(args.through)
    cal = xcals.get_calendar("XNYS", start=ANCHOR, end=through + pd.Timedelta(days=1))
    if through <= ANCHOR or not cal.is_session(through):
        raise ValueError("capture cutoff must be an exchange session after the historical anchor")
    if pd.Timestamp.now(tz="UTC") < cal.session_close(through) + pd.Timedelta(minutes=30):
        raise ValueError("daily quote capture waits for the completed regular session")
    cohort, terminal, aliases, successors = universe(args.through)
    tickers = set(cohort) if not args.pilot else {"AAPL", "BK", "CTVA", "XOM"}
    symbols = {ticker: aliases.get(ticker, ticker) for ticker in tickers - terminal}
    symbols.update({"SPY": "SPY", "VYLR": "VYLR"})
    issuers = {cohort[ticker] for ticker in tickers} | {successors[ticker] for ticker in tickers & successors.keys()}
    out = (HERE / "runtime" / args.batch).resolve()
    if out.parent != HERE / "runtime":
        raise ValueError("batch must be a single isolated runtime directory name")
    out.mkdir(exist_ok=False)
    (out / "quotes").mkdir()
    (out / "filings").mkdir()
    save(out / "capture_plan.json", {
        "through": args.through, "pilot": args.pilot, "issuer_count": len(issuers), "symbols": symbols,
        "terminal_original_symbols": sorted(terminal), "lifecycle_sha256": sha(LIFECYCLE),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "resumed_from": str(args.resume_from.resolve()) if args.resume_from else None,
    })
    kept_quotes, kept_filings = {}, {}
    if args.resume_from:
        prior_plan = read(args.resume_from / "capture_plan.json")
        prior = read(args.resume_from / "capture.json")
        if (
            prior["plan_sha256"] != sha(args.resume_from / "capture_plan.json")
            or prior_plan["through"] != args.through
            or prior_plan["lifecycle_sha256"] != sha(LIFECYCLE)
        ):
            raise ValueError("prior capture is from another source window")
        kept_quotes = {
            ticker: row for ticker, row in prior["quotes"].items()
            if ticker in symbols and prior_plan["symbols"][ticker] == symbols[ticker] and row["http_status"] == 200
        }
        kept_filings = {
            cik: rows for cik, rows in prior["filings"].items()
            if cik in issuers and rows and all(row["http_status"] == 200 for row in rows)
        }
        for row in [*kept_quotes.values(), *(row for rows in kept_filings.values() for row in rows)]:
            if verify_capture(Path(row["path"])) != row:
                raise ValueError("resumed source differs from its prior receipt")
    with ThreadPoolExecutor(max_workers=2) as pool:
        prices = pool.submit(
            quote_sources, out / "quotes", args.through, {ticker: symbols[ticker] for ticker in symbols.keys() - kept_quotes.keys()}
        )
        filings = pool.submit(filing_sources, out / "filings", issuers - kept_filings.keys(), args.through)
        quote_receipts, filing_receipts = kept_quotes | prices.result(), kept_filings | filings.result()
    save(out / "capture.json", {
        "quotes": quote_receipts, "filings": filing_receipts, "plan_sha256": sha(out / "capture_plan.json"),
        "all_http_200": all(row["http_status"] == 200 for row in [
            *quote_receipts.values(), *(row for issuer in filing_receipts.values() for row in issuer)
        ]),
        "admitted_for_execution": False,
    })


if __name__ == "__main__":
    main()
