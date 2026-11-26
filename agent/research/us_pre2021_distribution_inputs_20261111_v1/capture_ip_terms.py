"""Original pre-distribution ratio with separate captured completion evidence."""
from datetime import datetime, timezone
from bs4 import BeautifulSoup
from backtest.loaders._http import throttled_get
from backtest.loaders import sec_edgar_client as sec
from common import HERE, read, freeze, sha


def main():
    url = "https://www.sec.gov/Archives/edgar/data/1856485/000119312521265530/d225496dex991.htm"
    freeze(HERE / "ip_terms_plan.json",dict(url=url, role="Original1-for11 distribution terms; not completion by itself"))
    response = throttled_get(url,host_key="sec",min_interval=max(1.,sec._min_interval()),headers={"User-Agent":sec._user_agent()},timeout=30)
    path = HERE / "runtime/IP_ratio.html"
    path.write_bytes(response.content)
    row = dict(url=url,path=str(path),sha256=sha(path),http_status=response.status_code,captured_at_utc=datetime.now(timezone.utc).isoformat())
    if response.status_code == 200:
        text = path.with_suffix(".txt")
        text.write_text(" ".join(BeautifulSoup(response.content,"html.parser").get_text(" ",strip=True).split()))
        row.update(text_path=str(text),text_sha256=sha(text))
    receipts = read(HERE / "runtime/sources_v2/receipts.json")
    child = next(r for r in receipts if r["name"] == "SLVM_cover")
    index = read(child["index_path"])["filings"]["recent"]
    number = index["accessionNumber"].index("0001193125-21-265530")
    row["SEC_acceptance"] = index["acceptanceDateTime"][number]
    row["completion_evidence"] = next(r for r in receipts if r["name"] == "IP_terms")
    freeze(HERE / "ip_terms_receipt.json",row)
    print("IP_RATIO",response.status_code,row["SEC_acceptance"])


if __name__ == "__main__":
    main()
