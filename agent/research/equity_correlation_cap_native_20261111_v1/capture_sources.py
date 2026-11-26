"""Capture the maximum diversification paper, pinned upstream code and public metadata."""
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
        "paper.pdf":refs[0],
        "quantconnect.html":refs[1],
        "riskfolio_hc.txt":"https://raw.githubusercontent.com/dcajasn/Riskfolio-Lib/344b899eb72e5636330647f08e3c5d88a8f71a84/riskfolio/src/HCPortfolio.py",
        "riskfolio_license.txt":"https://raw.githubusercontent.com/dcajasn/Riskfolio-Lib/344b899eb72e5636330647f08e3c5d88a8f71a84/LICENSE",
        "youtube.html":"https://www.youtube.com/watch?v=__p7EusowMI",
        "x_original.html":"https://x.com/10kdiver/status/1584239106313158658",
        "x_thread_mirror.html":"https://en.rattibha.com/thread/1584239106313158658",
        "douyin.html":"https://jingxuan.douyin.com/m/video/7399307466627927335",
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
