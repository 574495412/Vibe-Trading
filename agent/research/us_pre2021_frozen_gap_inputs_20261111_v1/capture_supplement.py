"""Resolve absent issuer indexes and precise primary notices without guessed URLs."""
from pathlib import Path
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from backtest.loaders._http import throttled_get
from backtest.loaders import sec_edgar_client as sec
from common import HERE, STUDIES, read, save, sha


def main():
    out = HERE / "runtime/supplement_v1"
    out.mkdir(exist_ok=False)
    requests = [
        ("AEP_exchange_mapping", "https://www.nasdaqtrader.com/TraderNews.aspx?id=dtn2020-32"),
        ("XRX_exchange_mapping", "https://www.nasdaqtrader.com/TraderNews.aspx?id=dtn2021-36"),
        ("XRX_transfer_prior", "https://www.sec.gov/Archives/edgar/data/1770450/000119312521268295/d187894d8k.htm"),
        ("VNT_completed_distribution", "https://www.sec.gov/Archives/edgar/data/1659160/000119312520268470/d35176d8k.htm"),
    ]
    # SEC indexes retain exact filing acceptance and primary document basenames.
    for name, cik in (("APA_old_index", "0000006769"), ("XRX_index", "0001770450"),
                      ("VNT_index", "0001786842"), ("MYL_index", "0001623613")):
        requests.append((name, sec._SUBMISSIONS_URL.format(cik=cik)))
    bkr_file = STUDIES / "broad_universe_source_audit_20261105_v1/sec_raw/0001701605/submissions.json"
    data = read(bkr_file)["filings"]["recent"]
    filings = [{k:v[i] for k,v in data.items() if isinstance(v,list) and len(v)>i}
               for i,form in enumerate(data["form"]) if form == "8-K" and "2021-10-01" <= data["filingDate"][i] <= "2021-11-01"
               and "3.01" in data["items"][i].split(",")]
    assert len(filings) == 1
    f = filings[0]
    bkr_url = f"https://www.sec.gov/Archives/edgar/data/1701605/{f['accessionNumber'].replace('-', '')}/{f['primaryDocument']}"
    requests.append(("BKR_transfer_prior",bkr_url))
    units = STUDIES / "broad_price_units_20261105_v1"
    cached = read(units / "filings_parsed.json")["filings"] + read(units / "exhibits_parsed.json")["exhibits"]
    for name, accession, exhibit in (("TT_completed_separation", "0001466258-20-000089", False),
                                     ("RTX_completed_merger", "0001140361-20-007906", True)):
        found = [r for r in cached if r["filing"]["accessionNumber"] == accession and
                 ((r["filing"]["primaryDocument"] in r["url"]) != exhibit)]
        if exhibit:
            found = [r for r in found if "99-1" in r["url"] or "99_1" in r["url"]]
        assert len(found) == 1, (name, len(found))
        r = found[0]
        assert sha(r["file"]) == r["source_sha256"]
        requests.append((name,r["url"]))
    lookup = {r["url"]:r for r in cached}
    save(out / "plan.json",dict(requests=[dict(name=n,url=u) for n,u in requests],BKR_filing=f,
        BKR_index_path=str(bkr_file),BKR_index_sha256=sha(bkr_file),no_request_to_refused_investors_rtx_host=True))
    rows, refused = [], set()
    for name,url in requests:
        row = dict(name=name,url=url)
        host = urlparse(url).hostname
        try:
            if host in refused:
                row["status"] = "deferred_after_same_host_refusal"
            elif url in lookup:
                old = lookup[url]
                assert sha(old["file"]) == old["source_sha256"]
                row.update(status="captured",path=old["file"],sha256=old["source_sha256"],
                           SEC_filing=old["filing"],reused_exact_source=True)
            else:
                response = throttled_get(url, host_key=sec._HOST_KEY if "sec.gov" in host else host,
                    min_interval=max(1.,sec._min_interval()), headers={"User-Agent":sec._user_agent()},timeout=25)
                file = out / (name + (".json" if name.endswith("_index") else ".html"))
                file.write_bytes(response.content)
                row.update(path=str(file),sha256=sha(file),http_status=response.status_code,reused_exact_source=False)
                if response.status_code in (403,429): refused.add(host)
                response.raise_for_status()
                row["status"] = "captured"
                if name.endswith("_index"):
                    d=read(file)
                    assert str(d["cik"]).zfill(10) == dict(APA_old_index="0000006769",XRX_index="0001770450",VNT_index="0001786842",MYL_index="0001623613")[name]
                if name == "BKR_transfer_prior": row["SEC_filing"] = f
            if row["status"] == "captured" and not name.endswith("_index"):
                text = " ".join(BeautifulSoup(Path(row["path"]).read_bytes(),"html.parser").get_text(" ",strip=True).split())
                file = out / (name + ".txt")
                file.write_text(text)
                row.update(text_path=str(file),text_sha256=sha(file))
        except Exception as e:
            row.update(status="failure_retained",error_type=type(e).__name__)
        rows.append(row)
        save(out / "receipts.json",rows)
        print("SUPPLEMENT",name,row["status"],flush=True)


if __name__ == "__main__": main()
