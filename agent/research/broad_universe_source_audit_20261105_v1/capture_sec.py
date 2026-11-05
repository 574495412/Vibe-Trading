"""Capture all official SEC issuer leads with a bounded, restart-safe downloader."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import json
import threading
import time
import requests
from .identity_leads import HERE, sha, read, save

LOCK=threading.Lock()
NEXT=0.


def now(): return datetime.now(timezone.utc).isoformat()


def capture(url,path):
    global NEXT
    receipt_path=path.with_name(path.name+'.receipt.json')
    if receipt_path.exists():
        receipt=read(receipt_path)
        if receipt['url']!=url or not path.exists() or sha(path)!=receipt.get('sha256'):
            raise ValueError('Existing captured bytes changed')
        return receipt
    if path.exists():
        # Preserve unreceipted crash artifacts, never silently trust them.
        raise ValueError('Unreceipted existing capture: '+str(path))
    with LOCK:
        wait=max(0,NEXT-time.monotonic())
        if wait: time.sleep(wait)
        NEXT=time.monotonic()+.35
    started=now()
    try:
        response=requests.get(url,headers={'User-Agent':'Vibe-Trading/QuantResearch public-data audit'},timeout=(15,60))
        with path.open('xb') as f:f.write(response.content)
        receipt={'url':url,'started_at_utc':started,'captured_at_utc':now(),'http_status':response.status_code,
            'file':str(path),'sha256':sha(path),'bytes':path.stat().st_size,'status':'CAPTURED' if response.status_code==200 else 'HTTP_ERROR'}
        if response.status_code==200:
            try: response.json()
            except ValueError: receipt['status']='INVALID_JSON'
    except requests.RequestException as error:
        with path.open('xb') as f:f.write(b'')
        receipt={'url':url,'started_at_utc':started,'captured_at_utc':now(),'file':str(path),
            'sha256':sha(path),'bytes':0,'status':'NETWORK_ERROR','error':str(error)}
    save(receipt_path,receipt)
    return receipt


def one(cik):
    folder=HERE/'sec_raw'/cik;folder.mkdir(parents=True,exist_ok=True)
    records=[]
    submissions=capture('https://data.sec.gov/submissions/CIK'+cik+'.json',folder/'submissions.json');records.append(submissions)
    if submissions['status']=='CAPTURED':
        data=read(folder/'submissions.json')
        if str(data['cik']).zfill(10)!=cik: raise ValueError('Official issuer mismatch')
        for item in data['filings'].get('files',[]):
            if item['filingTo']>='2020-01-01' and item['filingFrom']<='2026-09-30':
                name=item['name']
                if '/' in name or not name.startswith('CIK'+cik+'-submissions-') or not name.endswith('.json'):
                    raise ValueError('Unexpected SEC history path')
                records.append(capture('https://data.sec.gov/submissions/'+name,folder/name))
    facts=capture('https://data.sec.gov/api/xbrl/companyfacts/CIK'+cik+'.json',folder/'companyfacts.json');records.append(facts)
    if facts['status']=='CAPTURED' and str(read(folder/'companyfacts.json')['cik']).zfill(10)!=cik:
        raise ValueError('Official companyfacts issuer mismatch')
    return {'cik':cik,'files':len(records),'bytes':sum(r['bytes'] for r in records),
        'statuses':{r['file']:r['status'] for r in records},'complete':all(r['status']=='CAPTURED' for r in records)}


def run():
    jobs=read(HERE/'sec_capture_jobs.json'); manifest=HERE/'sec_capture_plan.json'
    if not manifest.exists():
        save(manifest,{'started_at_utc':now(),'jobs_sha256':sha(HERE/'sec_capture_jobs.json'),
            'code_sha256':sha(Path(__file__)),'ciks':list(jobs['ciks']),'workers':3,'minimum_request_spacing_seconds':.35,
            'history_filing_range':['2020-01-01','2026-09-30'],'companyfacts_capture_is_current_vintage':True,
            'strategy_returns_loaded':False,'orders_enabled':False})
    plan=read(manifest)
    if plan['jobs_sha256']!=sha(HERE/'sec_capture_jobs.json') or plan['code_sha256']!=sha(Path(__file__)):
        raise ValueError('Capture plan changed')
    results=[]; failures=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(one,cik):cik for cik in jobs['ciks']}
        for future in as_completed(futures):
            try: results.append(future.result())
            except Exception as error: failures.append({'cik':futures[future],'error':f'{type(error).__name__}: {error}'})
            done=len(results)+len(failures)
            if done%25==0 or done==len(jobs['ciks']):
                print(json.dumps({'completed_ciks':done,'total':len(jobs['ciks']),'fully_captured':sum(r['complete'] for r in results),
                    'bytes':sum(r['bytes'] for r in results),'hard_failures':failures[-3:]}),flush=True)
    save(HERE/'sec_capture_summary.json',{'finished_at_utc':now(),'plan_sha256':sha(manifest),
        'results':sorted(results,key=lambda r:r['cik']),'failures':failures,'complete':not failures and all(r['complete'] for r in results),
        'strategy_returns_loaded':False,'orders_enabled':False})


if __name__=='__main__':run()
