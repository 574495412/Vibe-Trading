"""Capture source bytes and read relevant text through the native document tool."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path

import requests

from common import HERE, read, save, sha


def main():
    out=HERE/'runtime/sources_v1'
    out.mkdir(parents=True)
    protocol=read(HERE/'protocol.json')
    urls={
        'opap.txt':protocol['references'][0],
        'ang_2006_working.pdf':protocol['references'][1],
        'ang_2009.pdf':protocol['references'][2],
        'french.html':protocol['references'][3],
        'douyin.html':'https://jingxuan.douyin.com/m/video/7462249785119001895',
    }
    def capture(item):
        filename,url=item
        receipt=dict(url=url,captured_utc=datetime.now(timezone.utc).isoformat())
        try:
            response=requests.get(url,timeout=22)
            receipt.update(http=response.status_code,final_url=response.url,content_type=response.headers.get('Content-Type'))
            path=out/filename
            path.write_bytes(response.content)
            receipt.update(path=str(path),sha256=sha(path),bytes=path.stat().st_size)
        except requests.RequestException as exc:
            receipt.update(error=str(exc))
        return filename,receipt
    with ThreadPoolExecutor(max_workers=4) as pool:
        sources=dict(pool.map(capture,urls.items()))
    save(HERE/'sources.json',sources)
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(out)
    from src.tools.doc_reader_tool import read_document
    for filename,row in sources.items():
        if row.get('http')!=200 or not filename.endswith(('.txt','.pdf')):
            continue
        path=Path(row['path'])
        if filename.endswith('.txt'):
            slices=['']
        else:
            if path.read_bytes()[:5]!=b'%PDF-':
                continue
            slices=['1-3','4-7','8-11','12-15','16-19','20-23']
        for index,pages in enumerate(slices):
            result=json.loads(read_document(str(path),pages=pages))
            save(out/f'{path.stem}_read_{index}.json',result)
            if result.get('total_pages') and result.get('pages_read') and int(pages.split('-')[-1])>=result['total_pages']:
                break
    print({k:(v.get('http'),v.get('bytes')) for k,v in sources.items()},flush=True)


if __name__=='__main__':
    main()
