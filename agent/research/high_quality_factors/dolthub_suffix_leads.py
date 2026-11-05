"""Post-hoc suffix-stripping source leads; never a security mapping."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time

import pandas as pd
import requests

from research.high_quality_factors.dolthub_open_gaps import API, COMMIT, ROOT, classify, digest, gaps, sql_for
from research.high_quality_factors.sp500_admission_preflight import DATA, EXPECTED, verify_inputs

BASE_RECEIPT = ROOT / "DOLTHUB_OPEN_GAPS_RECEIPT.json"
BASE_HASH = "11f0094a55e92b72dd42067ef6602993e49b7ff0fb59ea2e151bf49c776e43d7"
PROTOCOL = ROOT / "DOLTHUB_SUFFIX_LEADS_PROTOCOL.md"
CACHE = ROOT / "data" / "dolthub_suffix_leads_7r5hhq"
SUFFIX = re.compile(r"^(.+)-([0-9]{6})$")


def bare(label: str) -> str:
    match = SUFFIX.fullmatch(label)
    return match.group(1) if match else label


def fetch(day: str, names: list[str]) -> None:
    sql = sql_for(day, names)
    path = CACHE / f"{day}.json"
    if path.exists():
        old = json.loads(path.read_text())
        if old.get("sql") != sql:
            raise ValueError("existing cache query differs")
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if digest(BASE_RECEIPT) != BASE_HASH:
        raise ValueError("exact-label receipt changed")
    code_hash, protocol_hash = digest(Path(__file__)), digest(PROTOCOL)
    original_code_hash = digest(ROOT / "dolthub_open_gaps.py")
    original = json.loads(BASE_RECEIPT.read_text())
    if original["status"] != "NOT_ADMITTED" or any(x["category"] != "no_exact_row" for x in original["records"]):
        raise ValueError("unexpected original exact-label results")
    original_keys = {(x["signal"], x["next_session"], x["ticker"]) for x in original["records"]}
    frame = gaps()
    derived_keys = {(str(x.signal.date()), str(x.date.date()), x.ticker) for x in frame.itertuples()}
    if len(original_keys) != 426 or original_keys != derived_keys:
        raise ValueError("exact-label gaps changed")
    frame = frame[frame.ticker.map(lambda x: SUFFIX.fullmatch(x) is not None)].copy()
    if len(frame) != 422:
        raise ValueError("suffix scope changed")
    frame["bare"] = frame.ticker.map(bare)
    groups = {str(day.date()):sorted(set(group.bare)) for day, group in frame.groupby("date", sort=True)}
    if args.fetch:
        CACHE.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(fetch, d, names) for d, names in groups.items()]
            for future in as_completed(futures):
                future.result()
    intervals = pd.read_parquet(DATA / "membership_intervals.parquet")
    responses, errors, file_hashes = {}, {}, {}
    for day, names in groups.items():
        path = CACHE / f"{day}.json"
        raw = None
        if path.exists():
            file_hashes[path.name] = digest(path)
            raw = json.loads(path.read_text())
        responses[day], error = classify(day, names, raw)
        if error:
            errors[day] = error
    rows = []
    for signal, subset in frame.groupby("signal", sort=True):
        active = intervals.loc[(intervals.start <= signal) &
                               (intervals.end.isna() | (signal < intervals.end)), "ticker"].tolist()
        if len(active) != len(set(active)):
            raise ValueError("overlapping active ticker labels")
        by_bare = {}
        for name in active:
            by_bare.setdefault(bare(name), []).append(name)
        for r in subset.itertuples():
            day = str(r.date.date())
            conflicts = sorted(x for x in by_bare[r.bare] if x != r.ticker)
            rows.append({"signal":str(signal.date()), "next_session":day, "source_label":r.ticker,
                         "bare_query":r.bare, "other_active_source_labels_same_bare":conflicts,
                         "ambiguous_active_labels":bool(conflicts),
                         "category":responses[day][r.bare]["category"]})
    rows.sort(key=lambda x:(x["next_session"], x["source_label"]))
    categories = ("unique_positive_open", "invalid_open", "no_exact_row", "query_unavailable")
    years = {str(year):{"suffix_pairs":sum(x["signal"].startswith(str(year)) for x in rows),
                         "active_label_collision_pairs":sum(x["signal"].startswith(str(year)) and x["ambiguous_active_labels"] for x in rows),
                         **{c:sum(x["signal"].startswith(str(year)) and x["category"] == c for x in rows) for c in categories}}
             for year in range(2011, 2026)}
    verify_inputs(DATA)
    if (digest(BASE_RECEIPT) != BASE_HASH or digest(Path(__file__)) != code_hash or
            digest(PROTOCOL) != protocol_hash or digest(ROOT / "dolthub_open_gaps.py") != original_code_hash or
            any(digest(CACHE / n) != h for n,h in file_hashes.items())):
        raise ValueError("input, code or response bytes changed")
    out = {"status":"LEADS_ONLY_NOT_ADMITTED", "fixed_commit":COMMIT, "base_receipt_sha256":BASE_HASH,
           "source_hashes":EXPECTED, "script_sha256":code_hash, "protocol_sha256":protocol_hash,
           "original_script_sha256":original_code_hash, "cache_sha256":file_hashes,
           "query_dates":len(groups), "failed_or_unavailable_dates":errors, "years":years, "records":rows,
           "limitations":["Post-hoc suffix stripping is not evidence of historical security identity.",
                          "A found open is not proof of an executable price, rights, or source vintage.",
                          "Collision checks only inspect contemporaneous source labels, not all historical reuse.",
                          "No results are used for investment selection or account replay."]}
    args.output.write_text(json.dumps(out, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"suffix_pairs":len(rows), "query_dates":len(groups), "unavailable_dates":len(errors),
                      "categories":{c:sum(x["category"] == c for x in rows) for c in categories},
                      "active_label_collision_pairs":sum(x["ambiguous_active_labels"] for x in rows),
                      "years":years}, indent=2))


if __name__ == "__main__":
    main()
