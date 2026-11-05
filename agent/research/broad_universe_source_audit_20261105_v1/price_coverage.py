"""Coverage and corporate-action inventory, without computing strategy returns."""
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import json
import math
from zoneinfo import ZoneInfo
import exchange_calendars as xcals
from .identity_leads import HERE,read,save,sha


def run():
    capture=read(HERE/'price_capture_summary.json');cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2026-10-02')
    expected={str(t.date()) for t in cal.sessions_in_range('2022-12-30','2026-09-30')}
    rows={};counts=Counter();failures=[]
    for record in capture['results']:
        symbol=record['symbol'];path=HERE/'price_candidates'/(symbol+'.json')
        if sha(path)!=record['sha256']:raise ValueError('Captured price changed')
        base={'queried_symbol':record['queried_symbol'],'source_sha256':record['sha256'],'http_status':record['http_status'],
            'financial_source_or_identity_verified':False,'nominal_execution_units_verified':False}
        if record['status']!='CAPTURED':rows[symbol]=base|{'status':'SOURCE_UNAVAILABLE'};counts['unavailable']+=1;continue
        chart=read(path).get('chart',{});result=chart.get('result')
        if chart.get('error') or not result:rows[symbol]=base|{'status':'CHART_ERROR','error':chart.get('error')};counts['unavailable']+=1;continue
        if len(result)!=1:raise ValueError('Ambiguous price response')
        item=result[0];meta=item['meta'];bars=item['indicators']['quote'][0];times=item.get('timestamp',[])
        if any(len(v)!=len(times) for v in bars.values()):raise ValueError('Unequal bar arrays')
        dates=[];valid=set();invalid=[]
        for i,epoch in enumerate(times):
            day=datetime.fromtimestamp(epoch,timezone.utc).astimezone(ZoneInfo('America/New_York')).date().isoformat();dates.append(day)
            values={k:bars.get(k,[None]*len(times))[i] for k in ('open','high','low','close','volume')}
            if day not in expected:continue
            ok=all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and (v>=0 if k=='volume' else v>0) for k,v in values.items())
            if ok and values['low']<=min(values['open'],values['close'])<=max(values['open'],values['close'])<=values['high']:valid.add(day)
            else:invalid.append({'date':day,'values':values})
        duplicate_dates=[d for d,n in Counter(dates).items() if n>1]
        actions={'splits':[],'dividends':[]}
        for kind in actions:
            for event in item.get('events',{}).get(kind,{}).values():
                day=datetime.fromtimestamp(event['date'],timezone.utc).astimezone(ZoneInfo('America/New_York')).date().isoformat()
                actions[kind].append({'ny_date':day,**event})
        missing=sorted(expected-valid);splits=actions['splits'];dividends=actions['dividends']
        rows[symbol]=base|{'status':'CANDIDATE_ONLY','provider_symbol':meta.get('symbol'),'currency':meta.get('currency'),
            'instrument_type':meta.get('instrumentType'),'exchange_timezone':meta.get('exchangeTimezoneName'),
            'provider_name':meta.get('longName') or meta.get('shortName'),'first_bar':min(dates) if dates else None,
            'last_bar':max(dates) if dates else None,'bars':len(times),'account_sessions_expected':len(expected),
            'valid_ohlcv_account_sessions':len(valid),'missing_or_invalid_account_sessions':missing,
            'duplicate_dates':duplicate_dates,'invalid_bars':invalid,'actions':actions,
            'post_cutoff_split_events':[r for r in splits if r['ny_date']>'2026-09-30'],
            'symbol_response_equal':meta.get('symbol')==record['queried_symbol'],
            'has_full_price_coverage':not missing and not duplicate_dates,'dividend_payment_dates_available':False}
        counts['successful_charts']+=1;counts['full_ohlcv_window']+=int(not missing and not duplicate_dates)
        counts['symbols_with_splits']+=int(bool(splits));counts['symbols_with_dividends']+=int(bool(dividends))
        counts['symbol_response_mismatch']+=int(meta.get('symbol')!=record['queried_symbol'])
    result={'created_at_utc':datetime.now(timezone.utc).isoformat(),'status':'PRICE_ACTION_CANDIDATES_NOT_EXECUTION_ADMITTED',
        'counts':dict(counts),'members':rows,'capture_summary_sha256':sha(HERE/'price_capture_summary.json'),
        'code_sha256':sha(Path(__file__)),'account_window':['2022-12-30','2026-09-30'],
        'missing_members_dropped':False,'split_adjusted_versus_nominal_prices_unresolved':True,
        'dividend_pay_dates_and_security_lifecycle_pending':True,'returns_calculated':False,'orders_enabled':False}
    save(HERE/'price_coverage.json',result)
    print(json.dumps({'counts':dict(counts),'unavailable':[s for s,r in rows.items() if r['status']!='CANDIDATE_ONLY'],
        'incomplete_window':[s for s,r in rows.items() if r['status']=='CANDIDATE_ONLY' and not r['has_full_price_coverage']]}))


if __name__=='__main__':run()
