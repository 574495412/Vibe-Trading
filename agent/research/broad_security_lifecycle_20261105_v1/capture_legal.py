"""Rate-limited original SEC filings; preserve every response immutably."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
from pathlib import Path
import threading
import time
import requests
from .source_package import HERE,read,save,sha

LOCK=threading.Lock();NEXT=0.


def one(key,job):
    global NEXT
    folder=HERE/'legal_filings';folder.mkdir(exist_ok=True)
    path=folder/(key+'.html');receipt_path=folder/(key+'.receipt.json')
    if receipt_path.exists():
        receipt=read(receipt_path)
        if sha(path)!=receipt['sha256'] or receipt['url']!=job['url']:raise ValueError('Previous capture changed')
        return receipt
    with LOCK:
        delay=max(0,NEXT-time.monotonic())
        if delay:time.sleep(delay)
        NEXT=time.monotonic()+.4
    start=datetime.now(timezone.utc).isoformat();error=None
    try:
        r=requests.get(job['url'],headers={'User-Agent':'Vibe-Trading public research research@example.com'},timeout=(15,60));body=r.content;status=r.status_code
    except requests.RequestException as exc:body=b'';status=None;error=str(exc)
    with path.open('xb') as f:f.write(body)
    receipt={'url':job['url'],'key':key,'file':str(path),'http_status':status,'sha256':sha(path),'bytes':len(body),
        'started_at_utc':start,'captured_at_utc':datetime.now(timezone.utc).isoformat(),'error':error,
        'labels':job['labels'],'filing':job['filing'],'status':'CAPTURED' if status==200 else 'UNAVAILABLE'}
    save(receipt_path,receipt);return receipt


def run():
    plan=read(HERE/'legal_filing_capture_plan.json')
    for p,digest in plan['sources'].items():
        if sha(p)!=digest:raise ValueError('Metadata changed')
    save(HERE/'legal_capture_implementation.json',{'code_sha256':sha(Path(__file__)),
        'plan_sha256':sha(HERE/'legal_filing_capture_plan.json'),'started_at_utc':datetime.now(timezone.utc).isoformat()})
    results=[];failures=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(one,k,j):k for k,j in plan['jobs'].items()}
        for future in as_completed(jobs):
            try:results.append(future.result())
            except Exception as exc:failures.append({'key':jobs[future],'error':str(exc)})
            if (len(results)+len(failures))%25==0:print({'completed':len(results),'failures':len(failures),'total':len(jobs)},flush=True)
    save(HERE/'legal_capture_summary.json',{'completed_at_utc':datetime.now(timezone.utc).isoformat(),'results':results,'failures':failures,
        'plan_sha256':sha(HERE/'legal_filing_capture_plan.json'),'orders_enabled':False})
    print({'captured':sum(r['status']=='CAPTURED' for r in results),'responses':len(results),'hard_failures':failures})


if __name__=='__main__':run()
