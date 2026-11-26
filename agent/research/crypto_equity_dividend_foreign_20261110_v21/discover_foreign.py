"""Fill early declaration/AGM gaps using retained HKEX search semantics."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import HERE, read, save, sha
from discover_hkex import query


def main():
    (HERE / "sources/hkex_archive").mkdir(parents=True, exist_ok=True)
    old = read(HERE.parent / "crypto_equity_dividend_sources_20261110_v17/hkex_discovery.json")
    stocks = {r["symbol"]: r for r in old["stocks"]}
    tasks = [(stocks[symbol], f"{year}-01-01", f"{year}-12-31", "Results")
             for symbol, years in [("0005.HK", [2018, 2019, 2021]), ("2318.HK", [2018, 2019, 2020, 2021])]
             for year in years]
    tasks += [(stocks["0005.HK"], f"{year}-01-01", f"{year}-12-31", "Earnings") for year in [2018, 2019]]
    tasks += [(stocks["0005.HK"], "2018-08-06", "2018-08-10", "Report")]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(query, tasks))
    save(HERE / "additional_discovery.json", results)
    assert all(r.get("complete") for r in results), [(r["symbol"], r.get("error"), r.get("total_records")) for r in results]
    records = {r["url"]: r for result in results for r in result["records"]}
    previous = read(HERE.parent / "crypto_equity_dividend_completion_20261110_v19/source_inventory.json")
    old_paths = {}
    for r in previous["records"]:
        path = HERE.parent / "crypto_equity_dividend_completion_20261110_v19/sources" / ("hkex_" + r["symbol"].split(".")[0] + "_" + Path(r["url"]).stem) / "original.pdf"
        if path.exists():
            old_paths[r["url"]] = str(path)
    save(HERE / "source_inventory.json", {"records": list(records.values()), "reusable_read_only_paths": old_paths})
    def relevant(r):
        title = " ".join(r["title"].upper().split())
        if r["symbol"] == "0005.HK":
            return ("HIGHLIGHTS" in title and not (r["release_time_hk"][:4] == "2021" and "INTERIM" in title)) or ("EARNINGS" in title and "FIRST QUARTER" in title) or "INTERIM REPORT 2018" in title
        return "PAYMENT OF" in title or (r["release_time_hk"][:4] == "2018" and "SIX MONTHS" in title)
    specs = [{"name": "hkex_" + r["symbol"].split(".")[0] + "_" + Path(r["url"]).stem,
              "url": r["url"], "role": r["title"] + "; published " + r["release_time_hk"] + " HK"}
             for r in records.values() if r["url"] not in old_paths and relevant(r)]
    save(HERE / "source_spec.json", specs)
    print({"complete_queries": len(results), "records": len(records), "new_pdf_captures_planned": len(specs)})


if __name__ == "__main__":
    main()
