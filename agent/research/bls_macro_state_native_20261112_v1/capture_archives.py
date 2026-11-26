"""Bounded, resumable public BLS archive capture; no factors or returns."""
from datetime import datetime,timezone
from pathlib import Path
import argparse
import re
import time
import requests
from common import HERE,read,save,sha

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--limit',type=int);args=parser.parse_args()
    selected=[]
    for kind in ['cpi','empsit']:
        for url in read(HERE/'runtime/sources'/f'{kind}_links.json'):
            month,day,year=re.search(r'_(\d{2})(\d{2})(\d{4})',url).groups();date=year+month+day
            if '20220101'<=date<='20260930':selected.append(dict(kind=kind,url=url,publication_url_date=f'{year}-{month}-{day}'))
    selected=sorted(selected,key=lambda r:(r['publication_url_date'],r['kind']))
    plan=HERE/'input_capture_plan.json'
    if not plan.exists():save(plan,dict(selected=selected,role='Source capture only;no economic labels',source_indices={str(p):sha(p) for p in (HERE/'runtime/sources').glob('*_links.json')},new_dividend_requests=0))
    else:assert read(plan)['selected']==selected
    destination=HERE/'runtime/releases';destination.mkdir(exist_ok=True)
    progress=HERE/'capture_progress.json';receipts=read(progress)['receipts'] if progress.exists() else []
    captured={r['url']:r for r in receipts if r['status']==200};attempts=0
    for item in selected:
        if item['url'] in captured:
            assert sha(captured[item['url']]['path'])==captured[item['url']]['sha256'];continue
        if args.limit is not None and attempts>=args.limit:break
        name=item['url'].rsplit('/',1)[-1]+'.txt';target=destination/name
        record={**item,'retrieved_at':datetime.now(timezone.utc).isoformat(),'route':'Jina Reader public URL proxy'}
        try:
            response=requests.get('https://r.jina.ai/'+item['url'],headers={'Accept':'text/markdown'},timeout=(8,25))
            target.write_bytes(response.content);record.update(status=response.status_code,path=str(target),sha256=sha(target),bytes=len(response.content))
            if response.status_code==200:captured[item['url']]=record
        except requests.RequestException as exc:
            record.update(status=0,error=type(exc).__name__)
        receipts.append(record);attempts+=1
        save(progress,dict(expected=len(selected),successful=len(captured),attempts=len(receipts),receipts=receipts,source_capture_complete=len(captured)==len(selected)))
        print('CAPTURE',len(captured),'/',len(selected),item['kind'],item['publication_url_date'],record['status'],flush=True)
        time.sleep(3)
    save(HERE/'capture_completion.json',dict(expected=len(selected),successful=len(captured),all_source_files_captured=len(captured)==len(selected),current_pass_attempts=attempts))

if __name__=='__main__':main()
