"""Preserve primary papers and publicly available source metadata."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import re
import subprocess

import requests

from common import HERE,read,save,sha


def main():
    out=HERE/'runtime/source_material'
    out.mkdir()
    refs=read(HERE/'protocol.json')['references']
    urls=dict(moreira_muir_pdf=refs[0],cederburg_pdf=refs[1],multifactor_pdf=refs[2],
              cepr_html='https://cepr.org/voxeu/video/volatility-managed-portfolios',
              x_search='https://x.com/search?q=%22volatility-managed%20portfolios%22',
              douyin_search='https://www.douyin.com/search/%E6%B3%A2%E5%8A%A8%E7%8E%87%E6%8B%A9%E6%97%B6')
    def fetch(row):
        name,url=row
        evidence=dict(url=url,received_utc=datetime.now(timezone.utc).isoformat())
        try:
            r=requests.get(url,timeout=22)
            path=out/(name+('.pdf' if name.endswith('_pdf') else '.html'))
            path.write_bytes(r.content)
            evidence.update(http=r.status_code,bytes=len(r.content),sha256=sha(path),path=str(path))
            if name=='cepr_html' and r.ok:
                evidence['youtube_ids']=sorted(set(re.findall(r'(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=)|youtu\.be/)([\w-]{11})',r.text)))
        except requests.RequestException as exc:
            evidence['error']=str(exc)
        return name,evidence
    with ThreadPoolExecutor(max_workers=5) as pool:
        receipts=dict(pool.map(fetch,urls.items()))
    clone=HERE/'runtime/replication_git'
    repo=lambda *args: subprocess.check_output(['git',*args],cwd=clone)
    commit=repo('rev-parse','HEAD').decode().strip()
    files={}
    for name in ('README.md','volatility_managed_portfolios.R'):
        raw=repo('show','HEAD:'+name)
        p=out/name
        p.write_bytes(raw)
        files[name]=dict(path=str(p),sha256=sha(p),bytes=len(raw))
    repo_files=repo('ls-tree','-r','--name-only','HEAD').decode().splitlines()
    receipts['github']=dict(url=refs[3],commit=commit,files=files,
                           license_file_found=any('license' in n.lower() for n in repo_files),
                           executed=False)
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(out)
    from src.tools.doc_reader_tool import read_document
    sections={'moreira_muir_pdf':['1-4','5-8','15-18'],'cederburg_pdf':['1-4','5-8'],
              'multifactor_pdf':['1-4','5-8','9-12']}
    for name,windows in sections.items():
        row=receipts[name]
        if row.get('http')==200 and Path(row['path']).read_bytes()[:5]==b'%PDF-':
            for pages in windows:
                result=json.loads(read_document(row['path'],pages=pages))
                save(out/f'{name}_{pages}.json',result)
    save(HERE/'sources.json',receipts)
    print({k:(v.get('http'),v.get('bytes')) for k,v in receipts.items()},flush=True)
    print('GITHUB',commit,'CEPR',receipts['cepr_html'].get('youtube_ids'),flush=True)


if __name__=='__main__':
    main()
