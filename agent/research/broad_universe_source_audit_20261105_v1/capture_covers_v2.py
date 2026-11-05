"""Official historical annual cover facts with XBRL entity/class contexts.

Use requests for HTTP and bundled-lxml parser subprocess. Retains failed urllib v1 captures. Never execute downloaded material.
This corroborates historical filed security labels, not vendor price continuity.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path
from collections import defaultdict
import hashlib
import json
import threading
import time
import requests
import subprocess

HERE=Path(__file__).resolve().parent
LOCK=threading.Lock(); NEXT=0.


def now():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):
    with Path(p).open('x') as f:json.dump(x,f,indent=2,sort_keys=True);f.write('\n')


def rows(columns):
    sizes={len(v) for v in columns.values()}
    if len(sizes)!=1:raise ValueError('SEC column lengths differ')
    return [dict(zip(columns,values)) for values in zip(*columns.values())]


def latest_annual(folder):
    data=read(folder/'submissions.json'); records=rows(data['filings']['recent'])
    for item in data['filings'].get('files',[]):
        if item['filingTo']>='2020-01-01' and item['filingFrom']<='2026-09-30':
            path=folder/item['name'];receipt=read(path.with_name(path.name+'.receipt.json'))
            if receipt['status']!='CAPTURED' or sha(path)!=receipt['sha256']:raise ValueError('History source not captured')
            records.extend(rows(read(path)))
    unique={}
    for r in records:
        accession=r['accessionNumber']
        if accession in unique and unique[accession]!=r:raise ValueError('Conflicting accession metadata')
        unique[accession]=r
    annual=[];asof=datetime.fromisoformat('2022-12-30T21:05:00+00:00')
    for r in unique.values():
        if r['form'] not in ('10-K','10-K/A','20-F','20-F/A','40-F','40-F/A') or not r.get('reportDate'):continue
        accepted=datetime.fromisoformat(r['acceptanceDateTime'].replace('Z','+00:00'))
        if accepted.tzinfo is None:raise ValueError('Naive accepted timestamp')
        available=accepted+timedelta(hours=1)
        if available<=asof:annual.append((r['reportDate'],available,r['accessionNumber'],r))
    return max(annual,key=lambda t:t[:3]) if annual else None


def download(url,path):
    global NEXT
    receipt_path=path.with_suffix('.receipt.json')
    if receipt_path.exists():
        receipt=read(receipt_path)
        if receipt['url']!=url or sha(path)!=receipt['sha256']:raise ValueError('Cover capture changed')
        return receipt
    if path.exists():raise ValueError('Unreceipted cover exists')
    with LOCK:
        delay=max(0,NEXT-time.monotonic())
        if delay:time.sleep(delay)
        NEXT=time.monotonic()+.5
    started=now()
    try:
        response=requests.get(url,headers={'User-Agent':'Vibe-Trading/QuantResearch public-data audit'},timeout=(15,60))
        body=response.content;status=response.status_code;error=None
    except requests.RequestException as exc:body=b'';status=None;error=str(exc)
    with path.open('xb') as f:f.write(body)
    receipt={'url':url,'started_at_utc':started,'captured_at_utc':now(),'http_status':status,
        'status':'CAPTURED' if status==200 else 'CAPTURE_ERROR','error':error,'sha256':sha(path),'bytes':len(body)}
    save(receipt_path,receipt);return receipt


def one(cik):
    folder=HERE/'sec_raw'/cik;deadline=time.monotonic()+7200
    while not (folder/'companyfacts.json.receipt.json').exists():
        if time.monotonic()>deadline:raise TimeoutError('SEC issuer capture not complete')
        time.sleep(2)
    subreceipt=read(folder/'submissions.json.receipt.json')
    if subreceipt['status']!='CAPTURED' or sha(folder/'submissions.json')!=subreceipt['sha256']:
        return {'cik':cik,'status':'NO_OFFICIAL_SUBMISSIONS'}
    latest=latest_annual(folder)
    if latest is None:return {'cik':cik,'status':'NO_AVAILABLE_ANNUAL'}
    period,available,accession,filing=latest
    doc=filing['primaryDocument']
    if '/' in doc or '..' in doc:raise ValueError('Unexpected primary document path')
    url=f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace("-","")}/{doc}'
    out=HERE/'official_covers_v2';out.mkdir(exist_ok=True);path=out/(cik+'__'+accession+'.html')
    receipt=download(url,path)
    base={'cik':cik,'accession':accession,'form':filing['form'],'report_date':period,'available_at':available.isoformat(),
        'primary_document':doc,'url':url,'file':str(path),'source_sha256':receipt['sha256']}
    if receipt['status']!='CAPTURED':return base|{'status':receipt['status']}
    extracted=json.loads(subprocess.check_output(['/Users/chrise/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3',str(HERE/'parse_cover_helper.py'),str(path)]));record=base|{'status':'COVER_PARSED',**extracted}
    destination=path.with_suffix('.facts.json')
    if destination.exists():
        if read(destination)!=record:raise ValueError('Cover parse changed on resume')
    else:save(destination,record)
    return {'cik':cik,'status':record['status'],'accession':accession,'symbols':[s for r in extracted['security_contexts'] for s in r['symbols']],
        'facts_file':str(destination),'facts_sha256':sha(destination),'bytes':receipt['bytes']}


def run():
    jobs=read(HERE/'sec_capture_jobs.json');plan_path=HERE/'cover_capture_plan_v2.json'
    if not plan_path.exists():save(plan_path,{'created_at_utc':now(),'jobs_sha256':sha(HERE/'sec_capture_jobs.json'),
        'code_sha256':sha(Path(__file__)),'helper_sha256':sha(HERE/'parse_cover_helper.py'),'parser_sha256':sha(HERE/'capture_covers.py'),'latest_annual_including_amendments':True,
        'asof':'2022-12-30T21:05:00+00:00','availability_delay_hours':1,'workers':3,
        'historical_price_identity_verified':False,'orders_enabled':False})
    plan=read(plan_path)
    if plan['code_sha256']!=sha(Path(__file__)) or plan['jobs_sha256']!=sha(HERE/'sec_capture_jobs.json'):raise ValueError('Cover plan changed')
    if plan['helper_sha256']!=sha(HERE/'parse_cover_helper.py') or plan['parser_sha256']!=sha(HERE/'capture_covers.py'):raise ValueError('Parser changed')
    results=[];failures=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(one,cik):cik for cik in jobs['ciks']}
        for future in as_completed(futures):
            try:results.append(future.result())
            except Exception as error:failures.append({'cik':futures[future],'error':f'{type(error).__name__}: {error}'})
            done=len(results)+len(failures)
            if done%25==0 or done==len(futures):print(json.dumps({'processed':done,'total':len(futures),'parsed':sum(r['status']=='COVER_PARSED' for r in results),'failures':failures[-2:]}),flush=True)
    save(HERE/'cover_capture_summary_v2.json',{'finished_at_utc':now(),'plan_sha256':sha(plan_path),
        'results':sorted(results,key=lambda r:r['cik']),'failures':failures,'orders_enabled':False})


if __name__=='__main__':run()
