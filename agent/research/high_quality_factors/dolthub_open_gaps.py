"""Fixed DoltHub source-label coverage check; never a strategy backtest."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import time

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import requests

from research.high_quality_factors.sp500_admission_preflight import DATA, EXPECTED, month_end_positions, verify_inputs

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "dolthub_open_gaps_7r5hhq"
PROTOCOL = ROOT / "DOLTHUB_OPEN_GAPS_PROTOCOL.md"
COMMIT = "7r5hhqcc65mufo48tlpr29bbts05pu3m"
API = "https://www.dolthub.com/api/v1alpha1/post-no-preference/stocks/master"
EXPECTED_GAPS = {2011:187, 2012:101, 2013:55, 2014:41, 2015:16, 2016:14,
                 2017:3, 2018:4, 2019:1, 2020:0, 2021:0, 2022:4,
                 2023:0, 2024:0, 2025:0}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def gaps() -> pd.DataFrame:
    """Reconstruct source gaps, never selecting by the second source."""
    if xcals.__version__ != "4.13.2":
        raise ValueError("exchange_calendars 4.13.2 required")
    verify_inputs(DATA)
    sessions = pd.DatetimeIndex(xcals.get_calendar("XNYS", start="2004-01-01", end="2026-01-05").schedule.index)
    positions = month_end_positions(sessions, 2011, 2025)
    intervals = pd.read_parquet(DATA / "membership_intervals.parquet")
    frames = []
    for i in positions:
        signal, nxt = sessions[i], sessions[i + 1]
        active = intervals.loc[(intervals.start <= signal) &
                               (intervals.end.isna() | (signal < intervals.end)), ["ticker"]].copy()
        if active.empty or active.ticker.isna().any() or active.ticker.duplicated().any():
            raise ValueError("missing, null or overlapping source membership")
        active["signal"], active["date"] = signal, nxt
        frames.append(active)
    panel = pd.concat(frames, ignore_index=True)
    dates = sorted({sessions[i + 1].to_pydatetime() for i in positions})
    prices = ds.dataset(DATA / "prices.parquet", format="parquet").to_table(
        columns=["date", "ticker", "open"], filter=ds.field("date").isin(dates)).to_pandas()
    if prices.duplicated(["date", "ticker"]).any():
        raise ValueError("duplicate source price keys")
    panel = panel.merge(prices, on=["date", "ticker"], how="left", validate="many_to_one", indicator=True)
    opening = pd.to_numeric(panel.open, errors="coerce")
    missing = panel.loc[~(np.isfinite(opening) & (opening > 0))].copy()
    actual = {year:int((missing.signal.dt.year == year).sum()) for year in EXPECTED_GAPS}
    if actual != EXPECTED_GAPS or len(missing) != 426:
        raise ValueError(f"gap counts differ from frozen preflight: {actual}")
    verify_inputs(DATA)
    return missing.sort_values(["date", "ticker"]).reset_index(drop=True)


def sql_for(day: str, tickers: list[str]) -> str:
    if not tickers or len(set(tickers)) != len(tickers):
        raise ValueError("empty or duplicated target labels")
    def quote(value: str) -> str:
        if not isinstance(value, str) or not value or "\x00" in value:
            raise ValueError("invalid ticker")
        return "'" + value.replace("'", "''") + "'"
    return (f"SELECT date, act_symbol, open FROM ohlcv AS OF '{COMMIT}' "
            f"WHERE date='{day}' AND act_symbol IN ({','.join(quote(x) for x in tickers)})")


def fetch_one(day: str, tickers: list[str]) -> None:
    """Cache exact responses, including failed HTTP/query statuses, for audit."""
    sql = sql_for(day, tickers)
    path = CACHE / f"{day}.json"
    if path.exists():
        old = json.loads(path.read_text())
        if old.get("sql") != sql:
            raise ValueError(f"existing cache query differs: {day}")
        if old.get("http_status") == 200 and old.get("response", {}).get("query_execution_status") == "Success":
            return
    entry = {"date":day, "sql":sql, "retrieved_utc":None, "http_status":None, "response":None, "error":None}
    for attempt in range(2):
        try:
            r = requests.get(API, params={"q":sql}, timeout=25)
            entry.update({"retrieved_utc":datetime.now(timezone.utc).isoformat(), "http_status":r.status_code,
                          "response":r.json(), "error":None})
            if r.status_code == 200 and entry["response"].get("query_execution_status") == "Success":
                break
        except (requests.RequestException, ValueError) as exc:
            entry.update({"retrieved_utc":datetime.now(timezone.utc).isoformat(), "http_status":None,
                          "response":None, "error":type(exc).__name__})
        if attempt == 0:
            time.sleep(1)
    path.write_text(json.dumps(entry, sort_keys=True, indent=2, allow_nan=False) + "\n")


def classify(day: str, targets: list[str], cached: dict | None) -> tuple[dict, str | None]:
    """No result is an absent row unless the provider completed the exact query."""
    unknown = {x:{"category":"query_unavailable", "open":None} for x in targets}
    if cached is None or cached.get("sql") != sql_for(day, targets):
        return unknown, "missing_or_mismatched_cache"
    response = cached.get("response")
    if (cached.get("http_status") != 200 or not isinstance(response, dict)
            or response.get("query_execution_status") != "Success"
            or response.get("sql_query") != cached["sql"]):
        return unknown, "http_query_error_or_limit"
    schema = [x.get("columnName") for x in response.get("schema", [])]
    if schema != ["date", "act_symbol", "open"] or not isinstance(response.get("rows"), list):
        return unknown, "unexpected_schema"
    rows = {}
    for row in response["rows"]:
        label = row.get("act_symbol")
        if row.get("date") != day or label not in targets or label in rows:
            return unknown, "unexpected_or_duplicate_row"
        raw = row.get("open")
        try:
            value = Decimal(str(raw)) if raw is not None and not isinstance(raw, bool) else None
        except InvalidOperation:
            value = None
        valid = value is not None and value.is_finite() and value > 0
        rows[label] = {"category":"unique_positive_open" if valid else "invalid_open",
                       "open":str(value) if valid else None}
    return {x:rows.get(x, {"category":"no_exact_row", "open":None}) for x in targets}, None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="fetch missing/failed fixed queries; otherwise offline")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    code_hash, protocol_hash = digest(Path(__file__)), digest(PROTOCOL)
    missing = gaps()
    grouped = {str(day.date()):list(group.ticker) for day, group in missing.groupby("date", sort=True)}
    if args.fetch:
        CACHE.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(fetch_one, day, labels) for day, labels in grouped.items()]
            for future in as_completed(futures):
                future.result()
    rows, errors, file_hashes = [], {}, {}
    for day, labels in grouped.items():
        path = CACHE / f"{day}.json"
        cached = None
        if path.exists():
            file_hashes[path.name] = digest(path)
            cached = json.loads(path.read_text())
        result, error = classify(day, labels, cached)
        if error:
            errors[day] = error
        for label in labels:
            item = missing[(missing.date == pd.Timestamp(day)) & (missing.ticker == label)].iloc[0]
            rows.append({"signal":str(item.signal.date()), "next_session":day, "ticker":label,
                         "original_gap":"absent_row" if item["_merge"] == "left_only" else "invalid_open",
                         **result[label]})
    cats = ("unique_positive_open", "invalid_open", "no_exact_row", "query_unavailable")
    years = {str(y):{"gaps":sum(x["signal"].startswith(str(y)) for x in rows),
                     **{c:sum(x["signal"].startswith(str(y)) and x["category"] == c for x in rows) for c in cats}}
             for y in EXPECTED_GAPS}
    verify_inputs(DATA)
    if digest(Path(__file__)) != code_hash or digest(PROTOCOL) != protocol_hash:
        raise ValueError("script or protocol changed during run")
    if any(digest(CACHE / name) != value for name, value in file_hashes.items()):
        raise ValueError("cached response changed during run")
    receipt = {"status":"NOT_ADMITTED", "purpose":"retrospective exact-label source coverage only",
               "fixed_commit":COMMIT, "source_hashes":EXPECTED, "script_sha256":code_hash,
               "protocol_sha256":protocol_hash, "cache_sha256":file_hashes,
               "query_dates":len(grouped), "failed_or_unavailable_dates":errors,
               "years":years, "records":rows,
               "limitations":["A matching ticker does not establish security identity, price basis or actual execution.",
                              "Known source vintage, historical event completeness and rights remain unverified.",
                              "No value is supplied to a factor, an investment selection or an account."]}
    args.output.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"gaps":len(rows), "query_dates":len(grouped), "unavailable_dates":len(errors),
                      "categories":{c:sum(x["category"] == c for x in rows) for c in cats}, "years":years}, indent=2))


if __name__ == "__main__":
    main()
