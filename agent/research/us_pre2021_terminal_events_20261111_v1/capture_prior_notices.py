"""Bounded lookup of notices preceding parent-code changes and HFC successor."""
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin
import re
from bs4 import BeautifulSoup

from backtest.loaders import sec_edgar_client as sec
from backtest.loaders._http import throttled_get
from capture_filings import capture
from common import HERE, read, save, sha


def main():
    out = HERE / "runtime/prior_notices_v1"
    out.mkdir(exist_ok=False)
    save(out / "plan.json", dict(purpose="Resolve announcement clocks without changing legal terms or returns",
        targets={"LB":"2021-08-03", "FBHS":"2022-12-15"}, lookback_days=35,
        original_8K_max_per_old_issuer=3, linked_press_release_maximum=1,
        extra_successor_cik="0001915657", extra_cik_basis="CIK in HFC original linked completion exhibit URL",
        no_historical_disclosure_time_guessed=True, full_strategy_admission=False))
    indexes = read(HERE / "runtime/indexes_v1/receipts.json")
    rows = []
    for symbol, effective in (("LB", "2021-08-03"), ("FBHS", "2022-12-15")):
        index = next(r for r in indexes if any(m["symbol"] == symbol for m in r["matches"]))
        source = read(index["path"])["filings"]["recent"]
        stop = datetime.fromisoformat(effective).date()
        begin = str(stop - timedelta(days=35))
        found = []
        for i, day in enumerate(source["filingDate"]):
            if begin <= day < effective and source["form"][i] == "8-K":
                found.append({k:v[i] for k,v in source.items() if isinstance(v,list) and len(v)>i})
        # Announcement-bearing reports first, then closest dates; no PnL input.
        found.sort(key=lambda r:(bool(set(r.get("items", "").split(",")) & {"7.01", "8.01"}),r["filingDate"]),reverse=True)
        for filing in found[:3]:
            acc = filing["accessionNumber"].replace("-", "")
            url = f"https://www.sec.gov/Archives/edgar/data/{int(index['issuer_cik'])}/{acc}/{filing['primaryDocument']}"
            row = capture(out, symbol + "_" + filing["accessionNumber"], url)
            row.update(symbol=symbol, role="prior_filing", SEC_filing=filing)
            rows.append(row)
            save(out / "receipts.json", rows)
            if row.get("http_status") in (403,429): return
            if row["status"] != "captured": continue
            soup = BeautifulSoup(Path(row["path"]).read_text(),"html.parser")
            for anchor in soup.find_all("a",href=True):
                target = urljoin(url,anchor["href"]).replace("http://www.sec.gov/","https://www.sec.gov/")
                if re.search(r"ex99|dex99|exhibit99|ex99_1|ex99-1",target,re.I):
                    news = capture(out,symbol + "_" + filing["accessionNumber"] + "_news",target)
                    news.update(symbol=symbol, role="prior_news",parent_filing=filing)
                    rows.append(news)
                    save(out / "receipts.json", rows)
                    break
    cik = "0001915657"
    response = throttled_get(sec._SUBMISSIONS_URL.format(cik=cik),host_key=sec._HOST_KEY,
        min_interval=max(1.,sec._min_interval()),headers={"User-Agent":sec._user_agent()},timeout=25)
    file = out / (cik + ".json")
    file.write_bytes(response.content)
    index_row = dict(role="HFC_successor_index", issuer_cik=cik,path=str(file),sha256=sha(file),http_status=response.status_code)
    rows.append(index_row)
    save(out / "receipts.json",rows)
    response.raise_for_status()
    source = read(file)["filings"]["recent"]
    for i, day in enumerate(source["filingDate"]):
        if "2022-03-14" <= day <= "2022-03-15" and source["form"][i] == "8-K":
            filing = {k:v[i] for k,v in source.items() if isinstance(v,list) and len(v)>i}
            acc = filing["accessionNumber"].replace("-", "")
            url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{filing['primaryDocument']}"
            row = capture(out,"DINO_" + filing["accessionNumber"],url)
            row.update(role="HFC_successor_completion_candidate",SEC_filing=filing)
            rows.append(row)
            save(out / "receipts.json",rows)
    print("PRIOR_NOTICE_CAPTURE",len(rows),"objects",flush=True)


if __name__ == "__main__": main()
