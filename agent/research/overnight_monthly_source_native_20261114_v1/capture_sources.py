"""Bounded public method/code audit snapshots; never execute remote code."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib
import json
import requests

HERE=Path(__file__).resolve().parent
COMMIT='9284efe6d0baea68e9da47fdc37a1bdf00bb0ca9'


def main():
    target=HERE/'runtime/sources';target.mkdir(parents=True,exist_ok=False)
    urls={'paper.pdf':'https://personal.lse.ac.uk/polk/research/TugOfWar.pdf',
        'github_tree.json':f'https://api.github.com/repos/brendanhan000/Overnight_vs_intraday/git/trees/{COMMIT}?recursive=1',
        'github_repo.json':'https://api.github.com/repos/brendanhan000/Overnight_vs_intraday',
        'portfolios.py':f'https://raw.githubusercontent.com/brendanhan000/Overnight_vs_intraday/{COMMIT}/ovi/core/portfolios.py',
        'decomposition.py':f'https://raw.githubusercontent.com/brendanhan000/Overnight_vs_intraday/{COMMIT}/ovi/core/decomposition.py'}
    receipts=[]
    for name,url in urls.items():
        record=dict(url=url,requested_at=datetime.now(timezone.utc).isoformat(),maximum_bytes=2*1024*1024,
                    automatic_retries=0,remote_code_executed=False)
        try:
            with requests.get(url,stream=True,allow_redirects=False,timeout=30)as response:
                body=bytearray();complete=True
                for chunk in response.iter_content(65536):
                    remaining=2*1024*1024-len(body)
                    if len(chunk)>remaining:body.extend(chunk[:remaining]);complete=False;break
                    body.extend(chunk)
                path=target/name;path.write_bytes(body)
                record.update(status=response.status_code,returned_url=response.url,path=str(path),
                    complete=complete,bytes=len(body),sha256=hashlib.sha256(body).hexdigest())
        except Exception as exc:record.update(status='unknown',error=type(exc).__name__+': '+str(exc))
        receipts.append(record)
        (HERE/'source_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n')
        print('METHOD_SOURCE',name,record['status'],record.get('bytes'),flush=True)
    assert all(r['status']==200 and r['complete']for r in receipts),'Preserve failed source;no implicit retry'


if __name__=='__main__':main()
