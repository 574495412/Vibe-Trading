"""Original common-share identity for three already available quote children."""
from pathlib import Path
from datetime import datetime, timezone
from bs4 import BeautifulSoup
import pandas as pd
from backtest.loaders import sec_edgar_client as sec
from backtest.loaders._http import throttled_get
from common import HERE, STUDIES, read, save, freeze, sha


def main():
    jobs = {"VNT":("0001786842","2020-10-09"), "VTRS":("0001792044","2020-11-16"), "WBD":("0001437107","2022-04-08")}
    freeze(HERE / "extra_cover_plan.json",dict(jobs={k:list(v) for k,v in jobs.items()},selection="First8K filed on/after stated date within90days"))
    out = HERE / "runtime/extra_covers_v1"
    out.mkdir(parents=True,exist_ok=False)
    results = []
    for child,(cik,day) in jobs.items():
        row = dict(child=child,cik=cik)
        try:
            path = STUDIES / "broad_universe_source_audit_20261105_v1/sec_raw" / cik / "submissions.json"
            if path.exists():
                index = read(path)
            else:
                index = sec.get_submissions(cik)
                path = out / (child + "_index.json")
                save(path,index)
            assert str(index["cik"]).zfill(10) == cik
            row.update(index_path=str(path),index_sha256=sha(path))
            df = pd.DataFrame(index["filings"]["recent"])
            dates = pd.to_datetime(df.filingDate)
            chosen = df[df.form.eq("8-K") & dates.ge(day) & dates.le(pd.Timestamp(day)+pd.Timedelta(days=90))].sort_values(["filingDate","accessionNumber"]).iloc[0]
            filing = {k:None if pd.isna(v) else v for k,v in chosen.to_dict().items()}
            url = "https://www.sec.gov/Archives/edgar/data/" + str(int(cik)) + "/" + filing["accessionNumber"].replace("-","") + "/" + filing["primaryDocument"]
            response = throttled_get(url,host_key="sec",min_interval=max(1.,sec._min_interval()),headers={"User-Agent":sec._user_agent()},timeout=30)
            path = out / (child + ".html")
            path.write_bytes(response.content)
            row.update(url=url,path=str(path),sha256=sha(path),http_status=response.status_code,SEC_filing=filing)
            response.raise_for_status()
            text = path.with_suffix(".txt")
            text.write_text(" ".join(BeautifulSoup(response.content,"html.parser").get_text(" ",strip=True).split()))
            row.update(status="captured",text_path=str(text),text_sha256=sha(text),captured_at_utc=datetime.now(timezone.utc).isoformat())
        except Exception as error:
            row.update(status="failure_retained",error=repr(error))
        results.append(row)
        save(out / "receipts.json",results)
        print(child,row["status"],flush=True)
        if row.get("http_status") in {403,429}:
            break


if __name__ == "__main__":
    main()
