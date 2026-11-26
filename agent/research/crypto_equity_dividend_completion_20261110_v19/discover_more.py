"""Extend the retained primary directory where Dividend title misses results."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import json

from common import HERE, read, save
from discover_hkex import query


def main():
    old = read(HERE.parent / "crypto_equity_dividend_sources_20261110_v17/hkex_discovery.json")
    stocks = {r["symbol"]:r for r in old["stocks"]}
    tasks = [(stocks[s],f"{year}-01-01",f"{year}-12-31","Results")
             for s in ["1299.HK","0001.HK","0700.HK","0941.HK"] for year in range(2018,2022)]
    tasks += [(stocks["2800.HK"],start,end,"Distribution") for start,end in
              [("2018-01-01","2020-12-31"),("2021-01-01","2023-12-31"),("2024-01-01","2026-09-30")]]
    tasks += [(stocks["2318.HK"],"2018-01-01","2026-09-30","Exchange")]
    with ThreadPoolExecutor(max_workers=3) as pool:
        searches=list(pool.map(query,tasks))
    save(HERE/"additional_discovery.json",searches)
    records={r["url"]:r for r in old["records"]}
    for result in searches:
        if result.get("complete"):
            records.update({r["url"]:r for r in result["records"]})
    selected=[r for r in records.values() if r["symbol"] not in {"3988.HK","1398.HK","0939.HK"}
              and not any(word in r["title"].lower() for word in ["forfeiture","unclaimed","poll results","voting results"])]
    # Results lookup is source discovery; retain all directory rows, but download
    # earnings/annual/interim statements rather than shareholder meeting votes.
    save(HERE/"source_inventory.json",{"created_at_utc":datetime.now(timezone.utc).isoformat(),
         "records":sorted(records.values(),key=lambda r:(r["symbol"],r["release_time_hk"],r["url"])),
         "selected_for_capture":selected,"admission":"PENDING_FIELD_AND_VISUAL_QA"})
    specs=[{"name":"hkex_"+r["symbol"].split('.')[0]+"_"+Path(r["url"]).stem,
            "url":r["url"],"role":r["title"]+"; published "+r["release_time_hk"]+" HK"} for r in selected]
    save(HERE/"source_spec.json",specs)
    print({"searches":len(searches),"failed":sum(r['status']=='failed' for r in searches),
           "incomplete":sum(not r.get('complete') for r in searches),"selected_PDFs":len(specs)},flush=True)


if __name__=="__main__":
    main()
