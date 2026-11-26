"""Retrieve exact index-selected covers and correct an erroneous Fortive CIK."""
from pathlib import Path
from bs4 import BeautifulSoup
from backtest.loaders._http import throttled_get
from backtest.loaders import sec_edgar_client as sec
from common import HERE, STUDIES, read, save, sha


def main():
    out=HERE/"runtime/missing_covers_v1"
    out.mkdir(exist_ok=False)
    indexes={r["name"]:r for r in read(HERE/"runtime/supplement_v1/receipts.json") if r["status"]=="captured"}
    jobs=[]
    for name,cik,symbol,forms,report in (
        ("APA_old_index","0000006769","APA",{"10-K"},"2019-12-31"),
        ("XRX_index","0001770450","XRX",{"10-K"},"2019-12-31"),
        ("MYL_index","0001623613","MYL",{"10-K","20-F"},"2019-12-31"),
        ("VNT_index","0001786842","VNT",{"10-Q"},"2020-09-25")):
        source=indexes[name]
        assert sha(source["path"])==source["sha256"]
        d=read(source["path"])["filings"]["recent"]
        found=[{k:v[i] for k,v in d.items() if isinstance(v,list) and len(v)>i}
            for i,f in enumerate(d["form"]) if f in forms and d["reportDate"][i]==report]
        if not found and symbol=="VNT":
            # Fiscal September period is selected by its actual filed report date.
            found=[{k:v[i] for k,v in d.items() if isinstance(v,list) and len(v)>i}
                for i,f in enumerate(d["form"]) if f=="10-Q" and d["reportDate"][i].startswith("2020-09")]
        assert len(found)==1,(symbol,len(found))
        f=found[0]
        url=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{f['accessionNumber'].replace('-','')}/{f['primaryDocument']}"
        jobs.append(dict(name=symbol+"_original_cover",symbol=symbol,cik=cik,url=url,SEC_filing=f,
            index_path=source["path"],index_sha256=source["sha256"]))
    membership=STUDIES/"us_pre2021_universe_inputs_20261111_v1/members.json"
    fortive=next(r for r in read(membership)["rows"] if r["symbol"]=="FTV")
    assert fortive["raw_source_cik"]=="0001659166"
    jobs.append(dict(name="VNT_completed_distribution_correct_cik",symbol="FTV",cik=fortive["raw_source_cik"],
        url="https://www.sec.gov/Archives/edgar/data/1659166/000119312520268470/d35176d8k.htm",
        identity_source=str(membership),identity_source_sha256=sha(membership),
        prior_erroneous_cik="0001659160",prior_404_retained=True))
    save(out/"plan.json",dict(jobs=jobs,no_symbol_inference_from_price=True))
    rows=[]
    for item in jobs:
        row=dict(item)
        try:
            response=throttled_get(item["url"],host_key=sec._HOST_KEY,min_interval=max(1.,sec._min_interval()),
                headers={"User-Agent":sec._user_agent()},timeout=25)
            p=out/(item["name"]+".html")
            p.write_bytes(response.content)
            row.update(path=str(p),sha256=sha(p),http_status=response.status_code)
            response.raise_for_status()
            text=" ".join(BeautifulSoup(response.content,"html.parser").get_text(" ",strip=True).split())
            file=out/(item["name"]+".txt");file.write_text(text)
            row.update(status="captured",text_path=str(file),text_sha256=sha(file))
        except Exception as error:
            row.update(status="failure_retained",error_type=type(error).__name__)
        rows.append(row);save(out/"receipts.json",rows)
        print("MISSING_COVER",item["name"],row["status"],flush=True)
        if row.get("http_status") in (403,429):break


if __name__=="__main__": main()
