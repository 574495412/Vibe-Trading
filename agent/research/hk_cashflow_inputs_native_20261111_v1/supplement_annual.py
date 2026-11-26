"""Capture explicitly linked original PDFs for annual-title variants."""
from time import monotonic,sleep
import re

import requests

from capture_statements import capture
from common import HERE,read,save,sha


def main():
    runtime=HERE/"runtime"
    stage=runtime/"statements_supplement_v1"
    stage.mkdir()
    utility=read(runtime/"statements_utility_v1/source_queue.json")
    expected={(r["symbol"],r["year"]) for r in utility["missing"]}
    selected=[]
    for batch in ("metadata_v1","metadata_wide_v1"):
        for issuer in read(runtime/batch/"metadata.json"):
            symbol=issuer["symbol"]
            for row in issuer.get("annual_title_candidates",[]):
                title=" ".join(row["title"].split())
                if symbol=="0002.HK":
                    match=re.fullmatch(r"(20\d{2}) Annual Report \(Integrated Report\)\s*\(with linked .*\)",title,re.I)
                elif symbol=="0006.HK":
                    match=re.fullmatch(r"Annual Report (20\d{2})",title,re.I)
                else:
                    continue
                if match and (symbol,int(match[1])) in expected and row["document_url"].endswith(".pdf"):
                    selected.append((symbol,int(match[1]),row))
    assert {(s,y) for s,y,_ in selected}==expected
    assert len({(s,y,row["news_id"]) for s,y,row in selected})==len(selected)
    save(stage/"source_queue.json",dict(documents=[dict(symbol=s,year=y,**r) for s,y,r in selected],
         original_missing=utility["missing"],protocol_sha256=sha(HERE/"protocol.json")))
    outputs=[]
    last=0
    with requests.Session() as session:
        session.headers.update({"User-Agent":"Vibe-Trading-Public-Research/0.1","Accept":"application/pdf"})
        for symbol,year,row in sorted(selected,key=lambda x:(x[0],x[1],x[2]["release_utc"])):
            receipt=dict(symbol=symbol,year=year,publication=row)
            try:
                sleep(max(0,1-(monotonic()-last)))
                last=monotonic()
                doc=capture(session,row,year,stage)
                out=stage/f"{symbol}_{year}_{row['news_id']}.json"
                save(out,dict(receipt,**doc))
                receipt.update(status="pages_captured",evidence_file=str(out),evidence_sha256=sha(out),
                               selected_page_count=len(doc["selected_pages"]),source_sha256=doc["source_sha256"])
            except (OSError,ValueError,RuntimeError) as exc:
                receipt.update(status="capture_failed",reason=str(exc))
            outputs.append(receipt)
            save(stage/"captures.json",outputs)
            print(symbol,year,row["news_id"],receipt["status"],receipt.get("reason",""),flush=True)


if __name__=="__main__":
    main()
