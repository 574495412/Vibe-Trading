"""Historical parent classes known by the fixed2020 anchor, not2022 covers."""
from pathlib import Path
from datetime import datetime, timezone
from bs4 import BeautifulSoup
import pandas as pd
from backtest.loaders import sec_edgar_client as sec
from backtest.loaders._http import throttled_get
from common import HERE, STUDIES, read, save, freeze, sha


def main():
    members = {r["symbol"]:r for r in read(STUDIES / "us_pre2021_universe_inputs_20261111_v1/members.json")["rows"]}
    names = [r["symbol"] for r in read(HERE / "protocol.json")["events"] if r["review_priority"]=="current2020plus_history"]
    freeze(HERE / "parent_cover_plan.json",dict(symbols=names,selection="Most recent10Q/10K accepted plus1h by2020Dec31 decision close",
        knowledge_cutoff="2020-12-31T21:00:00Z",archive_policy="Only SEC-advertised shards whose date ranges intersect2019-2020; reuse exact captured values when available"))
    folder = HERE / "runtime/parent_covers_v1"
    folder.mkdir(parents=True,exist_ok=False)
    provenance = read(STUDIES / "quarterly_earnings_inputs_20261105_v1/readiness_summary_v2.json")["sources"]
    results = []
    for symbol in names:
        cik = members[symbol]["raw_source_cik"]
        row = dict(symbol=symbol,cik=cik)
        try:
            path = STUDIES / "broad_universe_source_audit_20261105_v1/sec_raw" / cik / "submissions.json"
            index = read(path)
            assert str(index["cik"]).zfill(10)==cik
            inputs = {str(path):sha(path)}
            shards = [index["filings"]["recent"]]
            for advertised in index["filings"].get("files",[]):
                if advertised["filingFrom"] > "2020-12-31" or advertised["filingTo"] < "2019-01-01":
                    continue
                local = path.parent / advertised["name"]
                if str(local) in provenance:
                    assert sha(local)==provenance[str(local)]
                    data = read(local)
                elif symbol == "T" and advertised["name"]=="CIK0000732717-submissions-001.json":
                    local = HERE / "runtime/T_archived_index.json"
                    assert sha(local)==read(HERE / "T_archive_receipt.json")["sha256"]
                    data = read(local)
                else:
                    url = "https://data.sec.gov/submissions/" + advertised["name"]
                    data = sec._sec_get_json(url)
                    local = folder / advertised["name"]
                    freeze(local,data)
                inputs[str(local)] = sha(local)
                shards.append(data)
            candidates = {}
            for shard in shards:
                for i,form in enumerate(shard["form"]):
                    if form not in {"10-K","10-Q"} or not "2019-01-01"<=shard["filingDate"][i]<="2020-12-31":
                        continue
                    accepted = pd.Timestamp(shard["acceptanceDateTime"][i])
                    assert accepted.tzinfo is not None
                    if accepted+pd.Timedelta(hours=1)>pd.Timestamp("2020-12-31T21:00:00Z"):
                        continue
                    filing = {k:v[i] for k,v in shard.items() if isinstance(v,list)}
                    candidates[filing["accessionNumber"]] = filing
            selected = max(candidates.values(),key=lambda r:(r["acceptanceDateTime"],r["accessionNumber"]))
            url = "https://www.sec.gov/Archives/edgar/data/" + str(int(cik)) + "/" + selected["accessionNumber"].replace("-","") + "/" + selected["primaryDocument"]
            response = throttled_get(url,host_key="sec",min_interval=max(1.,sec._min_interval()),headers={"User-Agent":sec._user_agent()},timeout=30)
            file = folder / (symbol + ".html")
            file.write_bytes(response.content)
            row.update(path=str(file),sha256=sha(file),url=url,http_status=response.status_code,SEC_filing=selected,index_sources=inputs)
            response.raise_for_status()
            text = file.with_suffix(".txt")
            text.write_text(" ".join(BeautifulSoup(response.content,"html.parser").get_text(" ",strip=True).split()))
            row.update(text_path=str(text),text_sha256=sha(text),status="captured",captured_at_utc=datetime.now(timezone.utc).isoformat())
        except Exception as error:
            row.update(status="failure_retained",error=repr(error))
        results.append(row)
        save(folder / "receipts.json",results)
        print(symbol,row["status"],row.get("SEC_filing",{}).get("filingDate"),flush=True)
        if row.get("http_status") in {403,429}:
            break


if __name__ == "__main__":
    main()
