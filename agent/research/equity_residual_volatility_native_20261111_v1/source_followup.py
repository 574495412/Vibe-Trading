"""Archive the public source material and access limits used in the review."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re

from bs4 import BeautifulSoup
import requests

from common import HERE, save, sha

URLS={
    'international_working.pdf':'https://www.ruf.rice.edu/~yxing/AHXZ_011906.pdf',
    'twitter_research.html':'https://blog.x.com/en/insights/twitter-data-and-the-financial-markets',
    'robeco_x.html':'https://x.com/Robeco',
    'youtube_oembed.json':'https://www.youtube.com/oembed?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3DxUbJ21WcUWA&format=json',
}


def main():
    out=HERE/'runtime/source_followup_v1'
    out.mkdir()
    def fetch(item):
        name,url=item
        receipt={'url':url}
        try:
            response=requests.get(url,timeout=20)
            path=out/name
            path.write_bytes(response.content)
            receipt.update(http=response.status_code,path=str(path),sha256=sha(path),bytes=path.stat().st_size)
            if name=='twitter_research.html' and response.ok:
                text=re.sub(r'\s+',' ',' '.join(BeautifulSoup(response.text,'html.parser').stripped_strings))
                receipt['contains_primary_metrics']=all(k in text for k in ('S-Score','S-Volatility','S-Dispersion'))
                if receipt['contains_primary_metrics']:
                    (out/'twitter_research.txt').write_text(text)
        except requests.RequestException as exc:
            receipt['error']=str(exc)
        return name,receipt
    with ThreadPoolExecutor(max_workers=4) as pool:
        sources=dict(pool.map(fetch,URLS.items()))
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(out)
    from src.tools.doc_reader_tool import read_document
    paper=sources['international_working.pdf']
    if paper.get('http')==200 and Path(paper['path']).read_bytes()[:5]==b'%PDF-':
        for pages in ('1-3','5-9','28'):
            data=json.loads(read_document(paper['path'],pages=pages))
            save(out/f'international_pages_{pages}.json',data)
    save(HERE/'source_followup.json',sources)
    print({name:(row.get('http'),row.get('bytes')) for name,row in sources.items()},flush=True)


if __name__=='__main__':
    main()
