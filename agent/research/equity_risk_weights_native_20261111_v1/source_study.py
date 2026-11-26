"""Pin the public implementation and read the author's risk-budgeting paper."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path

import requests

from common import HERE, save, sha

COMMIT='11344b899eb72e5636330647f08e3c5d88a8f71a84'
URLS={
    'erc.pdf':'https://www.thierry-roncalli.com/download/erc.pdf',
    'riskfolio_hc.txt':f'https://raw.githubusercontent.com/dcajasn/Riskfolio-Lib/{COMMIT}/riskfolio/src/HCPortfolio.py',
    'riskfolio_license.txt':f'https://raw.githubusercontent.com/dcajasn/Riskfolio-Lib/{COMMIT}/LICENSE.txt',
    'x_search.html':'https://x.com/search?q=%22risk%20parity%22%20%22inverse%20volatility%22',
}


def main():
    out=HERE/'runtime/risk_sources'
    out.mkdir()
    def fetch(item):
        name,url=item
        receipt=dict(url=url,utc=datetime.now(timezone.utc).isoformat())
        try:
            r=requests.get(url,timeout=20)
            path=out/name
            path.write_bytes(r.content)
            receipt.update(http=r.status_code,path=str(path),sha256=sha(path),bytes=len(r.content))
        except requests.RequestException as exc:
            receipt['error']=str(exc)
        return name,receipt
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows=dict(pool.map(fetch,URLS.items()))
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(out)
    from src.tools.doc_reader_tool import read_document
    for pages in ('1-4','5-8','9-12'):
        if rows['erc.pdf'].get('http')==200:
            result=json.loads(read_document(rows['erc.pdf']['path'],pages=pages))
            save(out/f'erc_pages_{pages}.json',result)
    if rows['riskfolio_hc.txt'].get('http')==200:
        src=Path(rows['riskfolio_hc.txt']['path']).read_text()
        lines=src.splitlines()
        hits=[i for i,line in enumerate(lines) if 'def _naive_risk' in line or 'weights = 1 /' in line]
        extract=out/'riskfolio_extract.txt'
        extract.write_text('\n'.join('\n'.join(lines[max(0,i-3):i+29]) for i in hits))
        save(out/'riskfolio_extract_read.json',json.loads(read_document(str(extract))))
    save(HERE/'risk_sources.json',rows)
    print({k:(r.get('http'),r.get('bytes')) for k,r in rows.items()})


if __name__=='__main__':
    main()
