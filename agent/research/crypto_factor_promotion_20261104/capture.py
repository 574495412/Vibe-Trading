"""Append a real, public Binance spot capture; no account or order API exists."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent
BASE = "https://data-api.binance.vision/api/v3/"
SYMBOLS = ("BTCUSDT", "ETHUSDT")
REGISTRATION_FILE = "registration_v002.json"


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(root, name, endpoint, params):
    url = BASE + endpoint + "?" + urllib.parse.urlencode(params)
    entry = {"name": name, "transport": "binance_official_public_rest",
             "method": "GET", "url": url, "request": params,
             "requested_utc": now(), "http_status": None, "error": None}
    request = urllib.request.Request(url, headers={"User-Agent": "Vibe-Trading-Public-Research/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = response.read()
            entry["http_status"] = response.status
            entry["response_headers"] = {key: response.headers.get(key) for key in
                                           ("Date", "Content-Type", "Cache-Control")}
            json.loads(payload)  # preserve raw bytes, but reject a non-JSON body
            path = root / (name + ".json")
            with path.open("xb") as f:
                f.write(payload)
            entry.update({"path": path.name, "bytes": len(payload), "sha256": sha(path)})
    except (urllib.error.URLError, OSError, ValueError) as error:
        entry["error"] = type(error).__name__ + ": " + str(error)
    entry["received_utc"] = now()
    return entry


def capture(root=ROOT):
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    dest = root / "raw" / timestamp
    dest.mkdir(parents=True, exist_ok=False)
    tasks = []
    for symbol in SYMBOLS:
        tasks.append((symbol + "_daily", "klines", {"symbol": symbol, "interval": "1d", "limit": 35}))
        tasks.append((symbol + "_depth", "depth", {"symbol": symbol, "limit": 100}))
    symbols = json.dumps(SYMBOLS, separators=(",", ":"))
    tasks += [("book_ticker", "ticker/bookTicker", {"symbols": symbols}),
              ("exchange_info", "exchangeInfo", {"symbols": symbols})]
    started = now()
    with ThreadPoolExecutor(max_workers=3) as pool:
        entries = list(pool.map(lambda task: fetch(dest, *task), tasks))
    output = {"status": "CAPTURED" if all(e["error"] is None for e in entries) else "PARTIAL_CAPTURE",
              "captured_start_utc": started, "captured_end_utc": now(),
              "transport": "binance_official_public_rest", "source_base": BASE,
              "registration_path": REGISTRATION_FILE,
              "registration_sha256": sha(root / REGISTRATION_FILE),
              "capture_script_sha256": sha(Path(__file__)),
              "real_orders_enabled": False, "paper_orders_enabled": False,
              "records": entries}
    manifest = dest / "manifest.json"
    with manifest.open("x") as f:
        json.dump(output, f, indent=2)
        f.write("\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observe", action="store_true", help="Also append a verified observation, without placing orders")
    args = parser.parse_args()
    manifest = capture()
    result = {"manifest": str(manifest), "status": json.loads(manifest.read_text())["status"]}
    if args.observe:
        from observer import observe
        result["observation"] = str(observe(manifest))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
