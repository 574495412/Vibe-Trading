"""Pin methodology and missing primary issuer/class evidence."""
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from backtest.loaders._http import throttled_get
from backtest.loaders import sec_edgar_client as sec
from common import HERE,read,save,sha


def main():
    out=HERE/"runtime/sources_v1";out.mkdir(exist_ok=False)
    jobs=[dict(name="CRSP_return_method",url=read(HERE/"protocol.json")["source_methodology"],kind="pdf"),
        dict(name="ARNC_2020_registration",url="https://www.sec.gov/Archives/edgar/data/1790982/000110465920043327/tm2014164d1_s1.htm",kind="html"),
        dict(name="IR_2020Q3_completed_ratio",url="https://www.sec.gov/Archives/edgar/data/1699150/000162828020015382/iri-20200930.htm",kind="html")]
    save(out/"plan.json",dict(jobs=jobs,source_selection_before_event_return_calculation=True))
    rows=[];refused=set()
    for job in jobs:
        row=dict(job);host=urlparse(job["url"]).hostname
        try:
            if host in refused:row["status"]="deferred_after_same_host_refusal"
            else:
                response=throttled_get(job["url"],host_key=sec._HOST_KEY if host=="www.sec.gov" else host,
                    min_interval=max(1.,sec._min_interval()),headers={"User-Agent":sec._user_agent()},timeout=25)
                p=out/(job["name"]+"."+job["kind"]);p.write_bytes(response.content)
                row.update(path=str(p),sha256=sha(p),http_status=response.status_code)
                if response.status_code in (403,429):refused.add(host)
                response.raise_for_status()
                if job["kind"]=="pdf":assert response.content.startswith(b"%PDF")
                else:
                    text=" ".join(BeautifulSoup(response.content,"html.parser").get_text(" ",strip=True).split())
                    t=out/(job["name"]+".txt");t.write_text(text)
                    row.update(text_path=str(t),text_sha256=sha(t))
                row["status"]="captured"
        except Exception as e:row.update(status="failure_retained",error_type=type(e).__name__)
        rows.append(row);save(out/"receipts.json",rows)
        print("COMPLEX_PRIMARY_SOURCE",job["name"],row["status"],flush=True)


if __name__=="__main__":main()
