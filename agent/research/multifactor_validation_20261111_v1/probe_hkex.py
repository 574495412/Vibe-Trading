"""Read public HKEX form/metadata with a normal fixed-identity HTTP session.

No UA rotation, proxy rotation, challenge solving or third-party code execution.
Stop on a denied/non-JSON response. Raw observations remain local evidence.
"""
import html
import json
from pathlib import Path
import re
import time
from urllib.parse import urljoin,urlparse

import requests
import pandas as pd
from common import HERE,save,sha


def main():
    out=HERE/'runtime/hkex_request_v1';out.mkdir(parents=True,exist_ok=False)
    base='https://www1.hkexnews.hk';page=base+'/search/titlesearch.xhtml'
    session=requests.Session();session.headers['User-Agent']='Vibe-Trading public research data check'
    receipt={'stock_code':'00700','window':['2026-03-01','2026-03-31'],'requests':[],
             'reference_commit':'5850743013f66f4532e13856163964dded612545','remote_code_executed':False,
             'anti_crawling_features_used':False,'factor_or_account_returns_computed':False}
    def get(url,**kwargs):
        time.sleep(.75)
        r=session.get(url,timeout=30,**kwargs);r.raise_for_status();return r
    try:
        r=get(base+'/search/prefix.do',params={'callback':'callback','lang':'EN','type':'A','name':'00700','market':'SEHK'})
        (out/'prefix.txt').write_text(r.text)
        match=re.fullmatch(r'\s*callback\((.*)\);?\s*',r.text,re.S)
        if not match:raise ValueError('Prefix was not the expected public JSONP envelope')
        found=[x for x in json.loads(match.group(1)).get('stockInfo',[]) if x.get('code')=='00700']
        if len(found)!=1:raise ValueError('Exact stock-code identity was not unique')
        identity=found[0];receipt['identity']=identity
        r=get(page,params={'sortDir':'0','sortByRecordDate':'on','searchType':'0','category':'0','t1code':'-2','t2Gcode':'-2','t2code':'-2','documentType':'-1','rowRange':'0','lang':'EN'})
        (out/'search.html').write_text(r.text)
        view=re.search(r'javax\.faces\.ViewState.*?value="([^"]+)"',r.text)
        form=re.search(r'<form[^>]*action="([^"]+)"',r.text)
        if not view or not form:raise ValueError('Public JSF state/form missing')
        action=urljoin(base,html.unescape(form.group(1)))
        if urlparse(action).hostname!='www1.hkexnews.hk':raise ValueError('Unexpected form-action host')
        time.sleep(.75)
        posted=session.post(action,data={'j_idt10':'j_idt10','j_idt10:loadMoreRange':'100','javax.faces.ViewState':html.unescape(view.group(1)),'from':'20260301','to':'20260331'},timeout=30)
        posted.raise_for_status();(out/'posted.html').write_text(posted.text)
        previous=[]
        for limit in [10,20,40,80,160,320]:
            params={'sortDir':'0','sortByOptions':'DateTime','category':'0','market':'SEHK','stockId':str(identity['stockId']),
                    'documentType':'-1','fromDate':'20260301','toDate':'20260331','title':'','searchType':'0',
                    't1code':'-2','t2Gcode':'-2','t2code':'-2','rowRange':str(limit),'lang':'E'}
            r=get(base+'/search/titleSearchServlet.do',params=params,headers={'Accept':'application/json','Referer':page,'X-Requested-With':'XMLHttpRequest'})
            path=out/f'page_{limit}.json';path.write_text(r.text)
            data=r.json();raw=data.get('result')
            records=json.loads(raw) if isinstance(raw,str) and raw!='null' else raw or []
            if not isinstance(records,list):raise ValueError('Unknown result contract')
            if previous and records[:len(previous)]!=previous:raise ValueError('Cumulative pagination prefix changed')
            ids=[str(x['NEWS_ID']) for x in records]
            if len(ids)!=len(set(ids)):raise ValueError('Duplicate publication identity')
            receipt['requests'].append({'limit':limit,'rows':len(records),'has_next':data.get('hasNextRow'),'path':str(path),'sha256':sha(path)})
            previous=records
            if not data.get('hasNextRow',False):break
        else:raise ValueError('Bounded pagination incomplete')
        observed=[]
        for row in previous:
            text=html.unescape(re.sub(r'<[^>]+>',' ',row['DATE_TIME']))
            stamp=pd.to_datetime(' '.join(text.split()),dayfirst=True)
            if stamp.normalize()<pd.Timestamp('2026-03-01') or stamp.normalize()>pd.Timestamp('2026-03-31'):raise ValueError('Server ignored requested historical dates')
            if not re.search(r'\d{1,2}:\d{2}',text):raise ValueError('Release time lost intraday precision')
            observed.append({'news_id':str(row['NEWS_ID']),'release_hk':stamp.tz_localize('Asia/Hong_Kong').isoformat(),
                             'release_utc':stamp.tz_localize('Asia/Hong_Kong').tz_convert('UTC').isoformat()})
        receipt.update(status='metadata_contract_observed',records=len(previous),release_times=observed,
                       record_fields=sorted(previous[0]) if previous else [],historical_revision_clock_certified=False,
                       full_history_complete=False,native_hk_event_factor_ready=False)
        save(out/'release_times.json',observed)
    except Exception as exc:
        receipt.update(status='probe_incomplete',error_type=type(exc).__name__,reason=str(exc)[:180])
    save(HERE/'hkex_probe.json',receipt)
    print({k:v for k,v in receipt.items() if k not in {'requests','release_times'}},flush=True)


if __name__=='__main__':main()
