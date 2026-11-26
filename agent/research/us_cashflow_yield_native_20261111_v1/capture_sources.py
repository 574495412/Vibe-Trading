"""Capture the cash-flow-to-price sources, pinned upstream code and public metadata."""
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
        "french.html":refs[0],
        "sp_methodology.pdf":refs[1],
        "pacer_video_page.html":"https://www.paceretfs.com/resources/multimedia-library/pacer-cash-cows-etf-series",
        "pacer_summary.pdf":"https://www.paceretfs.com/media/Pacer_COWZ_Summary.pdf",
        "douyin.html":"https://www.douyin.com/video/7685766648334159150",
        "x_search.html":"https://x.com/search?q=%22free%20cash%20flow%20yield%22",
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
    for name,pages in (('sp_methodology.pdf',['1-4','11-14']),('pacer_summary.pdf',['1-2'])):
        row=records[name]
        if row.get('http')==200:
            for page in pages:
                result=json.loads(read_document(row['path'],pages=page))
                save(out/f'{Path(name).stem}_{page or "full"}.json',result)
    save(HERE/'sources.json',records)
    print({key:(v.get('http'),v.get('bytes')) for key,v in records.items()},flush=True)


if __name__=='__main__':
    main()
