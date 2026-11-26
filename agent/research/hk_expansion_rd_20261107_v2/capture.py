"""Read-only, immutable vendor capture for every frozen historical member."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from io import StringIO
import json
import re

import pandas as pd
import requests

from common import HERE, read, save, sha


def fetch(url, path, params=None):
    response = requests.get(url, params=params, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    receipt = {"url": response.url, "status": response.status_code, "sha256": sha(path), "received": datetime.now(timezone.utc).isoformat()}
    save(path.with_suffix(path.suffix + ".receipt.json"), receipt)
    response.raise_for_status()
    return response


def one(symbol):
    folder = HERE / "sources/capture_v1" / symbol
    folder.mkdir(parents=True, exist_ok=False)
    result = {"symbol": symbol}
    rows, errors = [], []
    sec = "hk" + symbol[:-3].zfill(5)
    for year in range(2018, 2027):
        try:
            end = min(f"{year}-12-31", "2026-09-30")
            payload = fetch("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get", folder / f"tencent_{year}.json",
                            {"param": f"{sec},day,{year}-01-01,{end},640,"}).json()
            values = payload["data"][sec].get("day", [])
            rows.extend(r[:6] for r in values if f"{year}-01-01" <= r[0] <= end)
        except Exception as exc:
            errors.append({"year": year, "error": str(exc)})
    frame = pd.DataFrame(rows, columns=["date", "open", "close", "high", "low", "volume"]).set_index("date").astype(float)
    assert frame.index.is_unique and frame.index.is_monotonic_increasing
    frame.to_csv(folder / "nominal.csv")
    result.update(raw_rows=len(frame), raw_first=frame.index[0] if len(frame) else None,
                  raw_last=frame.index[-1] if len(frame) else None, raw_errors=errors, nominal_sha256=sha(folder / "nominal.csv"))
    try:
        response = fetch("https://query1.finance.yahoo.com/v8/finance/chart/" + symbol, folder / "yahoo.json", {
            "period1": int(pd.Timestamp("2018-01-01", tz="UTC").timestamp()),
            "period2": int(pd.Timestamp("2026-10-01", tz="UTC").timestamp()),
            "interval": "1d", "events": "div,splits", "includeAdjustedClose": "true"})
        item = response.json()["chart"]["result"][0]
        assert item["meta"]["currency"] == "HKD"
        result.update(yahoo_status="ok", yahoo_bars=len(item["timestamp"]))
    except Exception as exc:
        result.update(yahoo_status="unavailable", yahoo_error=str(exc))
    print("CAPTURE", symbol, len(frame), result["yahoo_status"], flush=True)
    return result


def main():
    protocol = read(HERE / "protocol.json")
    symbols = protocol["cohorts"]["expanded50"] + ["2800.HK"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(one, symbols))
    # Delisted member is retained rather than replaced by a surviving stock.
    for name, url in {"hangseng_digrin": "https://www.digrin.com/stocks/detail/0011.HK/",
                      "hangseng_sp_global": "https://stockanalysis.com/quote/hkg/0011/dividend/"}.items():
        response = fetch(url, HERE / "sources/capture_v1" / (name + ".html"))
        tables = pd.read_html(StringIO(response.text))
        table = next(t for t in tables if any("dividend" in str(c).lower() and "date" in str(c).lower() for c in t.columns))
        table.to_csv(HERE / "sources/capture_v1" / (name + ".csv"), index=False)
    save(HERE / "capture_manifest.json", {"protocol_sha256": sha(HERE / "protocol.json"), "symbols": results,
                                          "sources": {str(p): sha(p) for p in (HERE / "sources/capture_v1").rglob("*") if p.is_file()},
                                          "orders_submitted": 0})


if __name__ == "__main__":
    main()
