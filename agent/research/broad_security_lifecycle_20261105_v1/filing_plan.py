"""Select recent legal-event filing candidates, independently of any factor rank."""
from datetime import datetime,timezone
from pathlib import Path
from .source_package import HERE,read,save,sha
from ..broad_universe_source_audit_20261105_v1.financial_coverage import metadata_rows

AUDIT=HERE.parent/'broad_universe_source_audit_20261105_v1'
ITEMS={'2.01','3.01','3.03','5.01','5.03'}


def run():
    inventory=read(HERE/'vendor_inventory.json');links=read(AUDIT/'anchor_security_links_v2.json')
    targets=sorted(set(inventory['members'])|{'BLK','XOM'}); jobs={};empty=[];sources={}
    for symbol in targets:
        identity=links['members'][symbol];cik=identity['issuer_cik'] or identity['historical_snapshot_cik']
        folder=AUDIT/'sec_raw'/cik;path=folder/'submissions.json';meta=read(path);sources[str(path)]=sha(path)
        rows=metadata_rows(meta['filings']['recent'])
        for source in meta['filings'].get('files',[]):
            p=folder/source['name']
            if not p.exists():continue
            sources[str(p)]=sha(p);rows.extend(metadata_rows(read(p)))
        unique={r['accessionNumber']:r for r in rows};possible=[]
        for r in unique.values():
            if r['form']!='8-K' or not '2023-01-01'<=r['filingDate']<='2026-11-05':continue
            if not set(r.get('items','').split(',')).intersection(ITEMS):continue
            possible.append(r)
        chosen=sorted(possible,key=lambda r:(r['acceptanceDateTime'],r['accessionNumber']),reverse=True)[:7]
        if not chosen:empty.append(symbol)
        for r in chosen:
            key=cik+'__'+r['accessionNumber']
            jobs.setdefault(key,{'cik':cik,'labels':[],'filing':r,
                'url':f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{r["accessionNumber"].replace("-", "")}/{r["primaryDocument"]}'})['labels'].append(symbol)
    save(HERE/'legal_filing_capture_plan.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'selection':'Latest seven 8-K filings per target, items 2.01/3.01/3.03/5.01/5.03, filed2023-01-01..capture; candidates only',
        'target_labels':targets,'no_matching_8k':empty,'jobs':jobs,'sources':sources,'workers':3,'minimum_start_interval_seconds':.4,
        'code_sha256':sha(Path(__file__)),'returns_loaded':False,'orders_enabled':False})
    print({'targets':len(targets),'filings':len(jobs),'no_matching_8k':empty})


if __name__=='__main__':run()
