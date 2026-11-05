"""Separate candidate capture for three primary-source documented ticker changes.

Does not replace original failures or establish price adjustment/rights parity.
"""
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import math
import time
import requests
import exchange_calendars as xcals
from .identity_leads import HERE, read, save, sha

ALIASES = {
    'ABC': {'symbol':'COR','cik':'0001140859','source':'ABC_COR_rename', 'effective_open_ny':'2023-08-30T09:30:00-04:00'},
    'FLT': {'symbol':'CPAY','cik':'0001175454','source':'FLT_CPAY_rename', 'effective_open_ny':'2024-03-25T09:30:00-04:00'},
    'PKI': {'symbol':'RVTY','cik':'0000031791','source':'PKI_RVTY_rename', 'effective_open_ny':'2023-05-16T09:30:00-04:00'},
}


def run():
    links=read(HERE/'anchor_security_links_v2.json');official=read(HERE/'official_capture/company_tickers.json')
    proof=read(HERE/'identity_exception_capture.json');price_plan=read(HERE/'price_capture_plan.json')
    plan_path=HERE/'alias_price_capture_plan.json'
    if not plan_path.exists():
        save(plan_path,{'created_at_utc':datetime.now(timezone.utc).isoformat(),'aliases':ALIASES,
            'code_sha256':sha(Path(__file__)),'source_evidence_sha256':sha(HERE/'identity_exception_capture.json'),
            'original_capture_plan_sha256':sha(HERE/'price_capture_plan.json'),'returns_loaded':False,
            'automatic_current_ticker_fallback':False,'original_failed_captures_preserved':True})
    plan=read(plan_path)
    if plan['code_sha256']!=sha(Path(__file__)) or plan['aliases']!=ALIASES:raise ValueError('Alias plan changed')
    if plan['source_evidence_sha256']!=sha(HERE/'identity_exception_capture.json'):raise ValueError('Evidence changed')
    expected={str(d.date()) for d in xcals.get_calendar('XNYS',start='2022-12-01',end='2026-10-02').sessions_in_range('2022-12-30','2026-09-30')}
    folder=HERE/'alias_price_candidates';folder.mkdir(exist_ok=True);results={}
    for original,rule in ALIASES.items():
        if links['members'][original]['issuer_cik']!=rule['cik']:raise ValueError('Anchor CIK disagreement')
        if {str(r['cik_str']).zfill(10) for r in official.values() if r['ticker']==rule['symbol']}!={rule['cik']}:
            raise ValueError('Current CIK disagreement')
        evidence_path=HERE/'identity_exception_sources'/(rule['source']+'.html')
        if sha(evidence_path)!=proof['sources'][rule['source']]['sha256']:raise ValueError('Primary evidence changed')
        symbol=rule['symbol'];url=f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1=1577836800&period2={price_plan["period2_epoch"]}&interval=1d&events=div%2Csplits&includeAdjustedClose=true'
        path=folder/(original+'__'+symbol+'.json');receipt_path=path.with_name(path.name+'.receipt.json')
        if receipt_path.exists():
            receipt=read(receipt_path)
            if sha(path)!=receipt['sha256'] or receipt['url']!=url:raise ValueError('Alias capture changed')
        else:
            time.sleep(.4);response=requests.get(url,headers={'User-Agent':'Mozilla/5.0 Vibe-Trading research'},timeout=(15,45))
            with path.open('xb') as f:f.write(response.content)
            receipt={'url':url,'http_status':response.status_code,'sha256':sha(path),'captured_at_utc':datetime.now(timezone.utc).isoformat()}
            save(receipt_path,receipt)
        result={'documented_change':rule,'receipt':receipt,'admitted_for_execution':False}
        data=read(path) if receipt['http_status']==200 else {};items=data.get('chart',{}).get('result')
        if not items:result['status']='SOURCE_UNAVAILABLE'
        else:
            if len(items)!=1 or items[0]['meta'].get('symbol')!=symbol:raise ValueError('Unexpected alias response')
            item=items[0];quote=item['indicators']['quote'][0];dates=[];valid=set()
            for i,epoch in enumerate(item.get('timestamp',[])):
                day=datetime.fromtimestamp(epoch,timezone.utc).astimezone(ZoneInfo('America/New_York')).date().isoformat();dates.append(day)
                if day not in expected:continue
                values={k:quote[k][i] for k in ('open','high','low','close','volume')}
                ok=all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and (v>=0 if k=='volume' else v>0) for k,v in values.items())
                if ok and values['low']<=min(values['open'],values['close'])<=max(values['open'],values['close'])<=values['high']:valid.add(day)
            missing=sorted(expected-valid);duplicates=len(dates)!=len(set(dates))
            result.update(status='CANDIDATE_ONLY',provider_name=item['meta'].get('longName'),
                expected_sessions=len(expected),valid_sessions=len(valid),missing_sessions=missing,
                duplicate_dates=duplicates,has_full_ohlcv_window=not missing and not duplicates,
                source_price_unit_and_corporate_action_admission=False)
        results[original]=result
    save(HERE/'alias_price_coverage.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'status':'DOCUMENTED_RENAME_CANDIDATES_ONLY','members':results,'plan_sha256':sha(plan_path),
        'price_returns_calculated':False,'orders_enabled':False})
    print({s:{k:v for k,v in r.items() if k in ('status','valid_sessions','expected_sessions','has_full_ohlcv_window')} for s,r in results.items()})


if __name__=='__main__':run()
