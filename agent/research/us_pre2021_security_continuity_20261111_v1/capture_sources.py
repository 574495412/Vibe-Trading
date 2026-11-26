"""Archive issuer evidence for frozen ticker changes, keeping failed sources."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json

import requests
from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path, data): Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def main():
    protocol = read(HERE / "protocol.json")
    folder = HERE / "runtime/sources"
    fallback = {"BLL":[
        "https://investors.ball.com/sec-filings/all-sec-filings/content/0000009389-22-000010/bll-20220427x8k.htm",
        "https://investors.ball.com/news-presentations/press-releases/detail/80/ball-reports-increased-first-quarter-2022-results"]}
    tokens = {"ANTM":["Anthem","ELV","June 28"],"BLL":["BALL","May 10","2022"],
              "FB":["Class A","META","June 9"],"NLOK":["NLOK","GEN","Nov. 8"],
              "WLTW":["WLTW","WTW","January 10","CUSIP"]}
    receipts = []
    for row in protocol["aliases"]:
        admitted = False
        for index, url in enumerate([row["url"], *fallback.get(row["anchor"],[])]):
            record = dict(anchor=row["anchor"],url=url,captured_at=datetime.now(timezone.utc).isoformat())
            try:
                response = requests.get(url,timeout=25)
                raw = folder / f"{row['anchor']}_{index}.html"
                raw.write_bytes(response.content)
                record.update(path=str(raw),sha256=sha(raw),http_status=response.status_code)
                response.raise_for_status()
                text = BeautifulSoup(response.text,"html.parser").get_text(" ",strip=True)
                required = tokens[row["anchor"]]
                assert all(t.casefold() in text.casefold() for t in required), "Required source facts absent"
                output = raw.with_suffix(".txt")
                output.write_text(text)
                record.update(status="original_issuer_facts_captured",text_path=str(output),text_sha256=sha(output),
                    original_protocol_publication_lead=row["published"], effective=row["effective"],
                    publication_clock_requires_separate_review=(row["anchor"]=="BLL" and index>0))
                admitted = True
            except Exception as error:
                record.update(status="source_failure_retained",error_type=type(error).__name__)
            receipts.append(record)
            save(HERE / "source_receipts.json",receipts)
            print("SOURCE",row["anchor"],record["status"],flush=True)
            if admitted:
                break
    save(HERE / "source_summary.json",dict(protocol_sha256=sha(HERE/"protocol.json"),
        captured_aliases=sorted({r["anchor"] for r in receipts if r["status"]=="original_issuer_facts_captured"}),
        receipts=str(HERE/"source_receipts.json"), independent_dissemination_certified=False))


if __name__=="__main__": main()
