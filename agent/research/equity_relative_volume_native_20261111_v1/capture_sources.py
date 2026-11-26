"""Capture the volume-premium paper, pinned upstream code and public metadata."""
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
    sources={
        'gkm_working.pdf':refs[0],
        'opap_volume_trend.txt':refs[2],
        'opap_license.txt':'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/9f053398c4995651d822e90d81526d0644c6f3e5/LICENSE',
        'lean_daily_volume.html':'https://www.quantconnect.com/docs/v2/writing-algorithms/indicators/supported-indicators/relative-daily-volume',
        'x_search.html':'https://x.com/search?q=%22relative%20volume%22%20%22stock%22',
        'douyin_search.html':'https://www.douyin.com/search/%E6%88%90%E4%BA%A4%E9%87%8F%E9%87%8F%E5%8C%96',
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
    for name,pages in (('gkm_working.pdf',['1-4','5-8','9-12','13-16']),('opap_volume_trend.txt',[''])):
        row=records[name]
        if row.get('http')==200:
            for page in pages:
                result=json.loads(read_document(row['path'],pages=page))
                save(out/f'{Path(name).stem}_{page or "full"}.json',result)
    save(HERE/'sources.json',records)
    print({key:(v.get('http'),v.get('bytes')) for key,v in records.items()},flush=True)


if __name__=='__main__':
    main()
