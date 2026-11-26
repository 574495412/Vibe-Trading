"""Capture the realized semivariance paper, pinned upstream code and public metadata."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
import os
from pathlib import Path

import requests

from common import HERE,read,save,sha


def main():
    out=HERE/'runtime/source_material'
    out.mkdir()
    refs=read(HERE/'protocol.json')['references']
    prefix='https://raw.githubusercontent.com/jonathancornelissen/highfrequency/eb0e84898ce1c44142726412529bbcf9e296a066/'
    sources={
        'paper.pdf':refs[0],
        'highfrequency_measures.txt':prefix+'R/realizedMeasures.R',
        'highfrequency_description.txt':prefix+'DESCRIPTION',
        'quantconnect_sortino.html':'https://www.quantconnect.com/research/15928/sortino-portfolio-optimization-with-alpha-streams-algorithms/',
        'youtube.html':'https://www.youtube.com/watch?v=0XImACx7bcI',
        'x_search.html':'https://x.com/search?q=Sortino%20downside%20deviation',
        'douyin_search.html':'https://www.douyin.com/search/Sortino',
    }
    def fetch(item):
        name,url=item
        result=dict(url=url,received_utc=datetime.now(timezone.utc).isoformat())
        try:
            r=requests.get(url,timeout=22)
            path=out/name
            path.write_bytes(r.content)
            result.update(http=r.status_code,sha256=sha(path),bytes=len(r.content),path=str(path))
        except requests.RequestException as exc:
            result['error']=str(exc)
        return name,result
    with ThreadPoolExecutor(max_workers=5) as pool:
        records=dict(pool.map(fetch,sources.items()))
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(out)
    from src.tools.doc_reader_tool import read_document
    for name,pages in (('paper.pdf',['1-4','5-8','9-12']),):
        row=records[name]
        if row.get('http')==200:
            for page in pages:
                result=json.loads(read_document(row['path'],pages=page))
                save(out/f'{Path(name).stem}_{page or "full"}.json',result)
    save(HERE/'sources.json',records)
    print({key:(v.get('http'),v.get('bytes')) for key,v in records.items()},flush=True)


if __name__=='__main__':
    main()
