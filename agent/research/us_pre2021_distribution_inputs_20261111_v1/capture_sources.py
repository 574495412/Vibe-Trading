"""Freeze original terms and contemporaneous child common-share covers."""
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlparse
from bs4 import BeautifulSoup
import pandas as pd
from backtest.loaders import sec_edgar_client as sec
from backtest.loaders._http import throttled_get
from common import HERE, STUDIES, read, save, freeze, sha

TERMS = {
    "BDX": "https://investors.bd.com/news-events/press-releases/detail/85/bd-announces-completion-of-embecta-corp-spinoff",
    "DTE": "https://www.dteenergy.com/us/en/newsroom/2021/DTE-Energy-Completes-Spin-Off-of-DT-Midstream.html",
    "EXC": "https://www.exeloncorp.com/newsroom/exelon-completes-separation-of-constellation",
    "FTV": "https://investors.fortive.com/sec-filings/all-sec-filings/content/0001193125-20-268470/d35176d8k.htm",
    "IBM": "https://newsroom.ibm.com/2021-11-03-IBM-Completes-the-Separation-of-Kyndryl",
    "IP": "https://www.sec.gov/Archives/edgar/data/51434/000119312521288895/d222775d8k.htm",
    "MRK": "https://www.sec.gov/Archives/edgar/data/1821825/000119312521180652/d49288d8k.htm",
    "O": "https://www.sec.gov/Archives/edgar/data/1873923/000110465921138494/tm2132857d1_8k.htm",
    "PFE": "https://www.sec.gov/Archives/edgar/data/78003/000119312520294847/d82880dex991.htm",
    "T": "https://www.sec.gov/Archives/edgar/data/732717/000119312522101751/d315217d8k.htm",
    "ZBH": "https://investor.zimmerbiomet.com/news-and-events/news/archive/03-01-2022-120035502",
}
CHILDREN = {"EMBC":"0001872789", "DTM":"0001842022", "CEG":"0001868275", "KD":"0001867072",
    "SLVM":"0001856485", "OGN":"0001821825", "ONL":"0001873923", "ZIMV":"0001876588"}


def main():
    out = HERE / "runtime/sources_v2"
    out.mkdir(parents=True, exist_ok=False)
    freeze(HERE / "source_capture_plan_v2.json", dict(terms=TERMS, child_cik_leads=CHILDREN,
        child_cover_selection="First8K from event date through180 days, then first10Q/10K if no8K; no return-based selection",
        source_code_sha256=sha(__file__)))
    receipts, refused = [], set()
    def capture(name, url, **metadata):
        row = dict(name=name, url=url, **metadata)
        host = urlparse(url).hostname
        try:
            if host in refused:
                row["status"] = "deferred_after_host_refusal"
            else:
                response = throttled_get(url, host_key="sec" if host == "www.sec.gov" else host,
                    min_interval=max(1., sec._min_interval()), headers={"User-Agent": sec._user_agent()}, timeout=30)
                path = out / (name + ".html")
                path.write_bytes(response.content)
                row.update(path=str(path), sha256=sha(path), http_status=response.status_code)
                if response.status_code in {403,429}:
                    refused.add(host)
                response.raise_for_status()
                text = out / (name + ".txt")
                text.write_text(" ".join(BeautifulSoup(response.content,"html.parser").get_text(" ",strip=True).split()))
                row.update(status="captured", text_path=str(text), text_sha256=sha(text), captured_at_utc=datetime.now(timezone.utc).isoformat())
        except Exception as error:
            row.update(status="failure_retained", error=repr(error))
        receipts.append(row)
        save(out / "receipts.json", receipts)
        print(name, row["status"], flush=True)
        return row
    # Retain all prior term bodies, including the IBM404, without refetching.
    original_terms = {r["name"]:r for r in read(HERE / "runtime/sources_v1/receipts.json")}
    for symbol, url in TERMS.items():
        name = symbol + "_terms"
        previous = original_terms[name]
        assert previous["url"] == url
        if previous.get("path"):
            assert sha(previous["path"]) == previous["sha256"]
        receipts.append(previous)
        save(out / "receipts.json", receipts)
    events = {r["publisher_lead"]["spinco"]:r for r in read(HERE / "protocol.json")["events"]}
    for child, cik in CHILDREN.items():
        current = STUDIES / "broad_universe_source_audit_20261105_v1/sec_raw" / cik / "submissions.json"
        try:
            if current.exists():
                index = read(current)
                source = dict(index_path=str(current), index_sha256=sha(current), reused_existing_index=True)
            else:
                index = sec.get_submissions(cik)
                assert str(index["cik"]).zfill(10) == cik
                path = out / (child + "_submissions.json")
                save(path, index)
                source = dict(index_path=str(path), index_sha256=sha(path), decoded_JSON_values_preserved=True,
                    index_url="https://data.sec.gov/submissions/CIK" + cik + ".json")
            rows = pd.DataFrame(index["filings"]["recent"])
            lower = pd.Timestamp(events[child]["date"])
            dates = pd.to_datetime(rows.filingDate)
            viable = rows[(dates >= lower) & (dates <= lower + pd.Timedelta(days=180))]
            choices = viable[viable.form.eq("8-K")]
            if choices.empty:
                choices = viable[viable.form.isin(["10-Q","10-K"])]
            if choices.empty:
                receipts.append(dict(name=child + "_cover",status="no_cover_in_current_index",cik=cik,**source))
                save(out / "receipts.json",receipts)
                continue
            selected = {k:None if pd.isna(v) else v for k,v in choices.sort_values(["filingDate","accessionNumber"]).iloc[0].to_dict().items()}
            url = "https://www.sec.gov/Archives/edgar/data/" + str(int(cik)) + "/" + selected["accessionNumber"].replace("-","") + "/" + selected["primaryDocument"]
            capture(child + "_cover",url,cik=cik,SEC_filing=selected,**source)
        except Exception as error:
            receipts.append(dict(name=child + "_cover",cik=cik,status="failure_retained",error=repr(error)))
            save(out / "receipts.json",receipts)
            print(child + "_cover", "failure_retained", flush=True)


if __name__ == "__main__":
    main()
