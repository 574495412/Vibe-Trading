"""Bounded original method/form requests; no alternate credentials or retries."""
from pathlib import Path
from datetime import datetime, timezone
import urllib.request
import hashlib
import json

HERE = Path(__file__).resolve().parent


def main():
    receipts = []
    jobs = {
        'alfred_form.html':'https://alfred.stlouisfed.org/series/downloaddata?seid=SAHMREALTIME',
        'fred_definition.html':'https://fred.stlouisfed.org/series/SAHMREALTIME',
        'author_howto.html':'https://stayathomemacro.substack.com/p/the-sahm-rule-step-by-step',
    }
    for name, url in jobs.items():
        target = HERE/'references'/name
        assert not target.exists()
        try:
            with urllib.request.urlopen(url, timeout=40) as response:
                body=response.read(2**20+1)
                assert len(body)<=2**20
                target.write_bytes(body)
                receipts.append(dict(url=url,status=response.status,final_url=response.url,
                    bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),path=str(target),
                    at=datetime.now(timezone.utc).isoformat(),retries=0))
        except Exception as exc:
            receipts.append(dict(url=url,error=repr(exc),retries=0))
        (HERE/'source_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n')
    print([(r['url'],r.get('status'),r.get('error')) for r in receipts])


if __name__=='__main__':main()
