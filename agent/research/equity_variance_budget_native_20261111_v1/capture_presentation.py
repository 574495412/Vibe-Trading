"""Read the author's slides associated with the public presentation."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path

import requests

from common import HERE,save,sha


def main():
    out=HERE/'runtime/presentation'
    out.mkdir()
    urls={
        'slides.pdf':'https://amoreira2.github.io/alan-moreira.github.io/SlidesVol.pdf',
        'youtube_oembed.json':'https://www.youtube.com/oembed?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3D2u7WsWPUqck&format=json',
    }
    def get(row):
        name,url=row
        result=dict(url=url)
        try:
            r=requests.get(url,timeout=18)
            file=out/name
            file.write_bytes(r.content)
            result.update(http=r.status_code,sha256=sha(file),path=str(file),bytes=len(r.content))
        except requests.RequestException as exc:
            result['error']=str(exc)
        return name,result
    with ThreadPoolExecutor(max_workers=2) as pool:
        evidence=dict(pool.map(get,urls.items()))
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(out)
    from src.tools.doc_reader_tool import read_document
    if evidence['slides.pdf'].get('http')==200:
        for pages in ('1-6','7-12','13-18'):
            data=json.loads(read_document(evidence['slides.pdf']['path'],pages=pages))
            save(out/f'slides_{pages}.json',data)
    save(HERE/'presentation.json',evidence)
    print({k:v.get('http') for k,v in evidence.items()},flush=True)


if __name__=='__main__':
    main()
