"""Latest quarterly/current-report covers for unresolved annual-cover labels."""
from pathlib import Path
from datetime import datetime,timedelta,timezone
import json
import subprocess
from .identity_leads import HERE,read,save,sha
from .capture_covers_v2 import rows,download


def run():
    previous=read(HERE/'historical_security_links.json')
    selected={s:r for s,r in previous['members'].items() if r['status']=='UNKNOWN' and r['candidate_ciks']}
    save(HERE/'recent_cover_plan.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'symbols':list(selected),'source_links_sha256':sha(HERE/'historical_security_links.json'),
        'selection':'Latest available 10-Q/10-Q/A/8-K/8-K/A before anchor, acceptance+1h; do not search based on price or return.',
        'code_sha256':sha(Path(__file__)),'orders_enabled':False})
    out=HERE/'official_cover_supplement';out.mkdir(exist_ok=False);results={}
    for symbol,lead in selected.items():
        observations=[]
        for cik in lead['candidate_ciks']:
            folder=HERE/'sec_raw'/cik;sub=read(folder/'submissions.json');filings=rows(sub['filings']['recent'])
            for item in sub['filings']['files']:
                if item['filingTo']>='2020-01-01' and item['filingFrom']<='2026-09-30':filings.extend(rows(read(folder/item['name'])))
            eligible=[]
            for filing in filings:
                if filing['form'] not in ('10-Q','10-Q/A','8-K','8-K/A'):continue
                available=datetime.fromisoformat(filing['acceptanceDateTime'].replace('Z','+00:00'))+timedelta(hours=1)
                if available<=datetime.fromisoformat('2022-12-30T21:05:00+00:00'):eligible.append((available,filing['accessionNumber'],filing))
            if not eligible:observations.append({'cik':cik,'status':'NO_AVAILABLE_CURRENT_REPORT'});continue
            available,acc,filing=max(eligible,key=lambda r:r[:2]);doc=filing['primaryDocument']
            if '/' in doc or '..' in doc:raise ValueError('Unexpected document path')
            path=out/(symbol+'__'+acc+'.html');url=f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace("-","")}/{doc}'
            receipt=download(url,path)
            record={'cik':cik,'accession':acc,'form':filing['form'],'available_at':available.isoformat(),
                'url':url,'path':str(path),'source_sha256':receipt['sha256'],'status':receipt['status']}
            if receipt['status']=='CAPTURED':
                record['securities']=json.loads(subprocess.check_output([
                    '/Users/chrise/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3',
                    str(HERE/'link_cover_helper.py'),str(path)]))
            observations.append(record)
        results[symbol]=observations
        print(json.dumps({'symbol':symbol,'source_symbols':[r['symbol'] for o in observations for r in o.get('securities',[])]}),flush=True)
    save(HERE/'recent_cover_evidence.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'plan_sha256':sha(HERE/'recent_cover_plan.json'),'results':results,'orders_enabled':False})


if __name__=='__main__':run()
