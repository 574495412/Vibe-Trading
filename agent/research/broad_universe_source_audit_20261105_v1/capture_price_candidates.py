"""Capture the complete historical cohort, including unavailable/delisted labels.

Prices are unadmitted candidate data. No factor signals or returns calculated.
Original labels are queried; only explicit punctuation conventions are adapted.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import quote
from collections import Counter
import json
import time
import threading
import requests
from .identity_leads import HERE,read,save,sha

LOCK=threading.Lock();NEXT=0.


def one(symbol,end):
    global NEXT
    vendor={'BF.B':'BF-B','BRK.B':'BRK-B'}.get(symbol,symbol)
    start=int(datetime(2020,1,1,tzinfo=timezone.utc).timestamp())
    url=f'https://query1.finance.yahoo.com/v8/finance/chart/{quote(vendor,safe="")}?period1={start}&period2={end}&interval=1d&events=div%2Csplits&includeAdjustedClose=true'
    folder=HERE/'price_candidates';folder.mkdir(exist_ok=True);path=folder/(symbol+'.json');receipt_path=folder/(symbol+'.receipt.json')
    if receipt_path.exists():
        receipt=read(receipt_path)
        if receipt['url']!=url or sha(path)!=receipt['sha256']:raise ValueError('Saved quote changed')
        return receipt
    with LOCK:
        delay=max(0,NEXT-time.monotonic())
        if delay:time.sleep(delay)
        NEXT=time.monotonic()+.25
    began=datetime.now(timezone.utc).isoformat();error=None
    try:
        response=requests.get(url,headers={'User-Agent':'Mozilla/5.0 Vibe-Trading research'},timeout=(15,45))
        body=response.content;status=response.status_code
    except requests.RequestException as exc:body=b'';status=None;error=str(exc)
    with path.open('xb') as f:f.write(body)
    result={'symbol':symbol,'queried_symbol':vendor,'url':url,'started_at_utc':began,'captured_at_utc':datetime.now(timezone.utc).isoformat(),
        'http_status':status,'bytes':len(body),'sha256':sha(path),'error':error,'status':'CAPTURED' if status==200 else 'UNAVAILABLE',
        'price_identity_verified':False,'nominal_execution_units_verified':False}
    save(receipt_path,result);return result


def run():
    symbols=read(HERE/'candidate_membership_20221230.json')['symbols'];plan_path=HERE/'price_capture_plan.json'
    if not plan_path.exists():
        save(plan_path,{'created_at_utc':datetime.now(timezone.utc).isoformat(),'code_sha256':sha(Path(__file__)),
            'symbols':symbols,'membership_sha256':sha(HERE/'candidate_membership_20221230.json'),
            'period1':'2020-01-01','period2_epoch':int(datetime.now(timezone.utc).timestamp()),
            'economic_cutoff':'2026-09-30','post_cutoff_actions_captured_for_unit_audit_only':True,
            'symbol_conventions':{'BF.B':'BF-B','BRK.B':'BRK-B'},'current_successor_ticker_fallback':False,
            'workers':3,'returns_calculated':False,'orders_enabled':False})
    plan=read(plan_path)
    if plan['code_sha256']!=sha(Path(__file__)) or plan['symbols']!=symbols:raise ValueError('Price capture plan changed')
    results=[];failures=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(one,s,plan['period2_epoch']):s for s in symbols}
        for future in as_completed(futures):
            try:results.append(future.result())
            except Exception as exc:failures.append({'symbol':futures[future],'error':str(exc)})
            done=len(results)+len(failures)
            if done%50==0 or done==len(symbols):print(json.dumps({'queried':done,'total':len(symbols),
                'http_statuses':dict(Counter(str(r['http_status']) for r in results)),'hard_failures':failures[-2:]}),flush=True)
    save(HERE/'price_capture_summary.json',{'finished_at_utc':datetime.now(timezone.utc).isoformat(),
        'results':sorted(results,key=lambda r:r['symbol']),'failures':failures,'plan_sha256':sha(plan_path),
        'admitted_for_execution':False,'returns_calculated':False,'orders_enabled':False})


if __name__=='__main__':run()
