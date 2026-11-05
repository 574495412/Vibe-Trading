"""Immutable public-source capture for the two known Tencent stock distributions.

Does not change historical accounts, forward policy, or any order. Each raw HTTP
response is retained with actual retrieval time, including unsuccessful responses.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent
DOCUMENTS = {
    "jd_declaration.pdf": "https://static.www.tencent.com/uploads/2021/12/23/ccd32f4f14059f0d22f44983c3994e41.pdf",
    "jd_payment.pdf": "https://static.www.tencent.com/uploads/2022/03/25/74608e2aecdd9669e1174e9c4d5fad50.pdf",
    "meituan_payment.pdf": "https://static.www.tencent.com/uploads/2023/03/24/a902bc1d78ebee80a4c239c4a7e290f2.pdf",
}
WINDOWS = {"9618.HK": ("2022-01-01", "2026-11-05"), "3690.HK": ("2023-01-01", "2026-11-05")}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def now():
    return datetime.now(timezone.utc).isoformat()


def fetch(output, filename, url, params=None):
    receipt = {"file": filename, "requested_at_utc": now(), "requested_url": url, "params": params}
    try:
        response = requests.get(url, params=params, headers={"User-Agent": "Mozilla/5.0"}, timeout=35)
        receipt.update(received_at_utc=now(), url=response.url, http_status=response.status_code)
        path = output / filename
        path.write_bytes(response.content)
        receipt.update(sha256=sha(path), bytes=len(response.content))
        response.raise_for_status()
        receipt["status"] = "downloaded_unadmitted"
    except Exception as exc:
        receipt.update(status="failed", error=f"{type(exc).__name__}: {exc}")
    write(output / (filename + ".receipt.json"), receipt)
    return receipt


def main(output):
    output.mkdir(parents=True, exist_ok=False)
    raw = output / "raw"
    raw.mkdir()
    write(output / "registration.json", {
        "registered_at_utc": now(), "script_sha256": sha(__file__),
        "documents": DOCUMENTS, "price_windows": WINDOWS,
        "github_first_search": {
            "queries": ['"9618.HK" "2022-01-20" site:github.com', '"3690.HK" "2023-01-05" site:github.com'],
            "outcome": "No relevant data package found in these targeted searches; unrelated gist not downloaded or executed.",
            "exhaustive_github_search": False,
        },
        "price_sources": ["Tencent unadjusted daily OHLCV", "Yahoo chart raw quote and events"],
        "signal_method": "For each known ex-date, include child ex-date close times distribution ratio in the parent's one-day gross economic return, alongside ordinary cash dividend. Reinvesting index only; no assertion of cash receipt or tradability.",
        "fixed_rules": "Use original factors, cohort, lookbacks, month ends and top-three. Compare every monthly target, including unchanged targets. Do not pick source or rule based on returns.",
        "account_scope": "No return recalculation until entitlement, delivery, fractional cash and execution assumptions have explicit coverage. Existing results remain untouched.",
        "historical_source_vintage_certified": False, "all_actions_covered": False,
        "orders_enabled": False, "promotion": "NOT_PROMOTED",
    })
    jobs = [(name, url, None) for name, url in DOCUMENTS.items()]
    for symbol, (start, end) in WINDOWS.items():
        jobs.append((symbol + "_yahoo.json", "https://query1.finance.yahoo.com/v8/finance/chart/" + symbol,
                     {"period1": int(pd.Timestamp(start, tz="UTC").timestamp()),
                      "period2": int(pd.Timestamp(end, tz="UTC").timestamp()),
                      "interval": "1d", "events": "div,splits", "includeAdjustedClose": "true"}))
        sec = "hk" + symbol.removesuffix(".HK").zfill(5)
        for year in range(int(start[:4]), int(end[:4]) + 1):
            begin, finish = max(start, f"{year}-01-01"), min(end, f"{year + 1}-01-01")
            jobs.append((f"{symbol}_tencent_{year}.json", "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get",
                         {"param": f"{sec},day,{begin},{(pd.Timestamp(finish) - pd.Timedelta(days=1)).date()},640,"}))
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(lambda job: fetch(raw, *job), jobs))
    write(output / "manifest.json", {"finished_at_utc": now(), "responses": receipts,
                                     "orders_enabled": False, "admitted": False})
    print(json.dumps({"output": str(output), "responses": len(receipts),
                      "failed": [r["file"] for r in receipts if r["status"] == "failed"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    main(parser.parse_args().output)
