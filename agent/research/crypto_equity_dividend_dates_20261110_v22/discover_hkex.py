"""Use the issuer search form's observed public GET contract and release times.

No hidden API, login, or account is used. Source HTML, requests, page counts and
failures remain inspectable. More than a displayed page is never assumed complete.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import requests

HERE = Path(__file__).resolve().parent
HOST = "https://www1.hkexnews.hk"


def stock(symbol):
    code = symbol.split(".")[0].zfill(5)
    path = HERE / "sources/hkex_archive" / ("stock_" + code + ".jsonp")
    params = {"lang": "EN", "type": "A", "name": code, "market": "SEHK", "callback": "callback"}
    url = HOST + "/search/prefix.do"
    if not path.exists():
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()
        path.write_bytes(response.content)
    text = path.read_text()
    result = json.loads(text[text.index("(")+1:text.rindex(")")])
    matches = [r for r in result["stockInfo"] if r["code"] == code]
    assert len(matches) == 1
    return {"symbol": symbol, **matches[0], "lookup_path": str(path), "lookup_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def query(task):
    info, start, end, title = task
    params = {"category": "0", "market": "SEHK", "stockId": info["stockId"], "searchType": "0", "documentType": "-1",
              "t1code": "-2", "t2Gcode": "-2", "t2code": "-2", "from": start.replace("-", ""), "to": end.replace("-", ""), "title": title}
    path = HERE / "sources/hkex_archive" / f"{info['code']}_{start}_{end}_{title.replace(' ', '_')}.html"
    receipt = {"symbol": info["symbol"], "start": start, "end": end, "search_title": title, "path": str(path)}
    try:
        url = HOST + "/search/titlesearch.xhtml?lang=en"
        request_url = requests.Request("GET", url, params=params).prepare().url
        if not path.exists():
            response = requests.get(url, params=params, timeout=35)
            response.raise_for_status()
            path.write_bytes(response.content)
        soup = BeautifulSoup(path.read_bytes(), "html.parser")
        total = re.search(r"Total records found:\s*([\d,]+)", soup.get_text(" ", strip=True))
        assert total, "no result-count evidence"
        records = []
        for row in soup.select("table tr"):
            release = row.select_one(".release-time")
            if not release:
                continue
            timestamp = re.search(r"\d\d/\d\d/\d{4}\s+\d\d:\d\d", release.get_text(" ", strip=True))
            assert timestamp
            released = datetime.strptime(timestamp[0], "%d/%m/%Y %H:%M").strftime("%Y-%m-%d %H:%M")
            codes = re.findall(r"\b\d{5}\b", row.select_one(".stock-short-code").get_text(" ", strip=True))
            assert not info["code"] or info["code"] in codes
            for a in row.select(".doc-link a[href]"):
                if ".pdf" not in a["href"].lower():
                    continue
                records.append({"symbol": info["symbol"], "release_time_hk": released, "stock_codes": codes,
                    "title": a.get_text(" ", strip=True), "headline": row.select_one(".headline").get_text(" ", strip=True),
                    "url": urljoin(HOST, a["href"]), "search_receipt": str(path), "search_url": request_url})
        receipt.update(status="captured", request_url=request_url, total_records=int(total[1].replace(",", "")),
                       displayed_pdf_records=len(records), complete=int(total[1].replace(",", "")) == len(records),
                       sha256=hashlib.sha256(path.read_bytes()).hexdigest(), records=records)
    except Exception as exc:
        receipt.update(status="failed", error=str(exc), records=[])
    return receipt


def main():
    (HERE / "sources/hkex_archive").mkdir(parents=True, exist_ok=True)
    events = json.loads((HERE.parent / "crypto_equity_dividend_cash_20261110_v15/event_catalog.json").read_text())
    symbols = sorted({e["symbol"] for e in events})
    with ThreadPoolExecutor(max_workers=3) as pool:
        stocks = list(pool.map(stock, symbols))
    periods = [("2018-01-01", "2020-12-31"), ("2021-01-01", "2023-12-31"), ("2024-01-01", "2026-09-30")]
    tasks = [(s, start, end, "Dividend") for s in stocks for start, end in periods]
    tasks += [(s, "2018-01-01", "2021-12-31", "Poll Results") for s in stocks if s["symbol"] in {"0939.HK", "1398.HK"}]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(query, tasks))
    # Preserve incomplete search evidence, then obtain independent one-year pages.
    retries = []
    for r in results:
        if r.get("total_records", 0) > r.get("displayed_pdf_records", 0):
            s = next(s for s in stocks if s["symbol"] == r["symbol"])
            for year in range(int(r["start"][:4]), int(r["end"][:4]) + 1):
                retries.append((s, max(r["start"], f"{year}-01-01"), min(r["end"], f"{year}-12-31"), r["search_title"]))
    if retries:
        with ThreadPoolExecutor(max_workers=3) as pool:
            results += list(pool.map(query, retries))
    records = {r["url"]: r for result in results if result.get("complete") for r in result["records"]}
    output = {"captured_at_utc": datetime.now(timezone.utc).isoformat(), "stocks": stocks, "searches": results,
              "records": sorted(records.values(), key=lambda r: (r["symbol"], r["release_time_hk"], r["url"])),
              "event_admission": "discovery only; identity, units, fields, cancellations and revisions still require notice review"}
    (HERE / "hkex_discovery.json").write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
    bank_records = [r for r in records.values() if r["symbol"] in {"0939.HK", "1398.HK"}
                    and "preference" not in r["title"].lower()]
    specs = [{"name": "hkex_" + r["symbol"].split(".")[0] + "_" + Path(r["url"]).stem,
              "url": r["url"], "role": r["title"] + "; released " + r["release_time_hk"] + " HK"} for r in bank_records]
    (HERE / "source_spec_hkex_banks.json").write_text(json.dumps(specs, indent=2, ensure_ascii=False) + "\n")
    print({"stock_identities": len(stocks), "searches": len(results), "failed_searches": sum(r["status"] == "failed" for r in results),
           "incomplete_searches": sum(not r.get("complete", False) for r in results), "unique_primary_records": len(records), "bank_PDFs": len(specs)})


if __name__ == "__main__":
    main()
