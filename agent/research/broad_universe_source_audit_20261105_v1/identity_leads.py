"""Historical issuer leads for the complete frozen cohort; no price selection."""
from collections import Counter, defaultdict
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import pandas as pd
from ..high_quality_factors.sec_ownership_longitudinal.audit import normalize_symbols

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'high_quality_factors/data/sec_ownership_snapshot_a9c886a'


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path): return json.loads(Path(path).read_text())
def save(path,data):
    with Path(path).open('x') as f: json.dump(data,f,indent=2,sort_keys=True);f.write('\n')


def run():
    membership=read(HERE/'candidate_membership_20221230.json'); symbols=membership['symbols']
    snapshot=read(SOURCE/'snapshot.json'); expected_manifest='b21f03ff5e346ab1a7a6fe4ca6910de9e9fd1aec23a69439eab4cee7f2547095'
    if sha(SOURCE/'snapshot.json')!=expected_manifest: raise ValueError('Historical source manifest changed')
    expected={str(r['year']):r['files'][0]['sha256'] for r in snapshot['tables']['insider_filings']['manifests']}
    frames=[]; sources={str(SOURCE/'snapshot.json'):expected_manifest,
        str(HERE/'candidate_membership_20221230.json'):sha(HERE/'candidate_membership_20221230.json')}
    for year in ('2021','2022'):
        path=SOURCE/(year+'.parquet')
        if sha(path)!=expected[year]: raise ValueError('Historical parquet changed')
        sources[str(path)]=expected[year]
        frames.append(pd.read_parquet(path,columns=['accession','formType','filingDate','availableAt','availabilitySource','issuerCik','issuerName','issuerTicker','rawArchiveKey']))
    frame=pd.concat(frames,ignore_index=True)
    frame['filed']=pd.to_datetime(frame.filingDate,utc=True)
    frame=frame[(frame.filed>=pd.Timestamp('2021-12-30',tz='UTC'))&(frame.filed<pd.Timestamp('2022-12-30',tz='UTC'))].copy()
    frame['label']=normalize_symbols(frame.issuerTicker)
    frame['cik']=frame.issuerCik.astype(str).str.zfill(10)
    if not frame.cik.str.fullmatch(r'\d{10}').all(): raise ValueError('Invalid issuer CIK')
    # Multiple reporting-owner records are not independent issuer evidence.
    frame=frame.drop_duplicates(['accession','label','cik','issuerName'])
    current=read(HERE/'official_capture/company_tickers.json'); current_by=defaultdict(set)
    for row in current.values(): current_by[row['ticker']].add(str(row['cik_str']).zfill(10))
    sources[str(HERE/'official_capture/company_tickers.json')]=sha(HERE/'official_capture/company_tickers.json')
    grouped={s:g for s,g in frame.groupby('label')}; labels={}; counts=Counter()
    for symbol in symbols:
        group=grouped.get(symbol); candidates=[]
        if group is not None:
            for cik, rows in group.groupby('cik'):
                records=[]
                for _,row in rows.sort_values(['filed','accession']).iterrows():
                    records.append({'accession':row.accession,'form':row.formType,'filing_date':row.filed.date().isoformat(),
                        'issuer_name':row.issuerName,'source_ticker':row.issuerTicker,'raw_archive_key':row.rawArchiveKey})
                candidates.append({'cik':cik,'names':sorted(rows.issuerName.unique().tolist(),key=lambda v:'' if v is None else v),
                    'filings':len(records),'first_filing':records[0]['filing_date'],'last_filing':records[-1]['filing_date'],
                    'records':records})
        classification='one_historical_issuer' if len(candidates)==1 else 'multiple_historical_issuers' if candidates else 'no_exact_historical_issuer'
        counts[classification]+=1
        labels[symbol]={'class':classification,'historical_candidates':candidates,
            'current_exact_ticker_ciks':sorted(current_by[symbol]),
            'current_punctuation_alternative_lead_only':sorted(current_by[symbol.replace('.','-')]) if '.' in symbol else [],
            'historical_security_identity_verified':False,'price_identity_verified':False}
    result={'status':'HISTORICAL_ISSUER_LEADS_NOT_SECURITY_ADMISSION','created_at_utc':datetime.now(timezone.utc).isoformat(),
        'requested_date':'2022-12-30','historical_filing_window':['2021-12-30','2022-12-30 exclusive'],
        'date_only_filings_exclude_decision_day':True,'cohort_count':len(symbols),'counts':dict(counts),
        'source_missing_issuer_names_retained':int(frame.issuerName.isna().sum()),
        'labels':labels,'sources':sources,'code_sha256':sha(Path(__file__)),
        'normalization':'Existing paired outer ASCII quote and whitespace stripping only; no fuzzy match or resolvedTicker use.',
        'missing_members_dropped':False,'strategy_returns_loaded':False,'orders_enabled':False}
    save(HERE/'issuer_leads.json',result)
    jobs={}
    for symbol,row in labels.items():
        for c in row['historical_candidates']:
            jobs.setdefault(c['cik'],set()).add(symbol)
        if not row['historical_candidates']:
            for cik in row['current_exact_ticker_ciks']+row['current_punctuation_alternative_lead_only']:
                jobs.setdefault(cik,set()).add(symbol)
    save(HERE/'sec_capture_jobs.json',{'created_at_utc':result['created_at_utc'],'issuer_leads_sha256':sha(HERE/'issuer_leads.json'),
        'purpose':'Official SEC submissions and facts coverage; current-only leads are not backdated identity decisions.',
        'ciks':{c:sorted(s) for c,s in sorted(jobs.items())},'orders_enabled':False})
    print(json.dumps({'cohort':len(symbols),'counts':dict(counts),'cik_capture_jobs':len(jobs),
        'exceptions':{s:[c['cik'] for c in r['historical_candidates']] for s,r in labels.items() if r['class']!='one_historical_issuer'}}))


if __name__=='__main__':run()
