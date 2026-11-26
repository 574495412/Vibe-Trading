"""Read the publisher's paper, video transcript and public discussion metadata."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path

from bs4 import BeautifulSoup
import requests

from common import HERE, save, sha

URLS={
    'erc.pdf':'https://www.thierry-roncalli.com/download/erc.pdf',
    'mit_transcript.pdf':'https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/2aa2fec3d040b7d3746ca7ba5c192041_8TJQhQ2GZ0Y.pdf',
    'x_thread_links.html':'https://nassimtaleb.org/2020/05/symposium-risk-parity/',
    'douyin.html':'https://jingxuan.douyin.com/m/video/7592553471644077363',
}


def main():
    out=HERE/'runtime/source_followup'
    out.mkdir()
    def fetch(item):
        name,url=item
        result={'url':url}
        try:
            response=requests.get(url,timeout=22)
            path=out/name
            path.write_bytes(response.content)
            result.update(http=response.status_code,bytes=len(response.content),path=str(path),sha256=sha(path))
            if name=='x_thread_links.html' and response.ok:
                soup=BeautifulSoup(response.content,'html.parser')
                result['original_status_links']=sorted({a['href'] for a in soup.find_all('a',href=True)
                    if ('twitter.com/' in a['href'] or 'x.com/' in a['href']) and '/status/' in a['href']})
        except requests.RequestException as exc:
            result['error']=str(exc)
        return name,result
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows=dict(pool.map(fetch,URLS.items()))
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(out)
    from src.tools.doc_reader_tool import read_document
    for name,record in rows.items():
        if name.endswith('.pdf') and record.get('http')==200:
            for pages in ('1-4','5-8','9-12','13-16','17-20','21-24'):
                result=json.loads(read_document(record['path'],pages=pages))
                save(out/f'{Path(name).stem}_{pages}.json',result)
                if result.get('total_pages',999)<=int(pages.split('-')[-1]):
                    break
    save(HERE/'source_followup.json',rows)
    print({key:(v.get('http'),v.get('bytes')) for key,v in rows.items()},flush=True)


if __name__=='__main__':
    main()
