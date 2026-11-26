"""Cached original SEC inputs only; frozen legacy endpoint convention."""
from pathlib import Path
import re
import pandas as pd
from common import HERE,STUDIES,read,sha,save


def prepare(schedule,decisions,members,output):
    old=read(STUDIES/'quarterly_earnings_inputs_20261105_v1/readiness_summary_v2.json')['sources']
    index_paths={Path(p).parent.name:Path(p) for p in old if p.endswith('/submissions.json')}
    targets={m['raw_source_cik'] for m in members if m['raw_source_cik']}|{'0001841666','0001318605'}
    for cik in targets:
        p=STUDIES/'broad_universe_source_audit_20261105_v1/sec_raw'/cik/'submissions.json'
        if p.exists():index_paths[cik]=p
    for row in read(STUDIES/'us_pre2021_terminal_events_20261111_v1/runtime/indexes_v1/receipts.json'):
        if row['status']=='captured':index_paths[row['issuer_cik']]=Path(row['path'])
    extras={Path(p).name:Path(p) for p in old if 'submissions-' in Path(p).name}
    dist=STUDIES/'us_pre2021_distribution_inputs_20261111_v1'
    for row in read(dist/'runtime/parent_covers_v1/receipts.json'):
        for p in row.get('index_sources',{}):
            if 'submissions-' in Path(p).name:extras[Path(p).name]=Path(p)
    extras['CIK0000732717-submissions-001.json']=dist/'runtime/T_archived_index.json'
    for receipt in ['runtime/extra_covers_v1/receipts.json','runtime/sources_v2/receipts.json']:
        for row in read(dist/receipt):
            if row.get('index_path') and row.get('cik'):index_paths[row['cik']]=Path(row['index_path'])
    identities={m['symbol']+'.US':m['raw_source_cik'] for m in members}
    identities['TSLA.US']='0001318605'
    sources,records_by_cik={},{}
    def source(path):
        path=str(path);digest=sha(path)
        if path in old:assert old[path]==digest,path
        sources[path]=digest
        return read(path)
    for cik in sorted(targets):
        path=index_paths.get(cik)
        if path is None:continue
        data=source(path)
        assert str(data['cik']).zfill(10)==cik
        shards=[data['filings']['recent']]
        for advertised in data['filings'].get('files',[]):
            if advertised['filingFrom']>'2026-09-30' or advertised['filingTo']<'2020-01-01':continue
            part=extras.get(advertised['name'],path.parent/advertised['name'])
            if part.exists():shards.append(source(part))
        seen={}
        for records in shards:
            fields=(records[k] for k in ['form','items','accessionNumber','acceptanceDateTime','reportDate'])
            for form,items,accession,accepted,reported in zip(*fields,strict=True):
                if form!='8-K' or '2.02' not in (items or '').split(',') or not accepted or not reported:continue
                stamp=pd.Timestamp(accepted)
                if stamp.tzinfo is None or pd.isna(stamp) or not pd.Timestamp('2020-01-01',tz='UTC')<=stamp<=pd.Timestamp('2026-09-30T23:59:59Z'):continue
                value=accepted,reported
                assert accession not in seen or seen[accession]==value,(cik,accession)
                seen[accession]=value
        records_by_cik[cik]=seen
    closes=pd.DatetimeIndex(schedule.close)
    windows={}
    for cik,records in records_by_cik.items():
        windows[cik]=[]
        for accession,(accepted,reported) in records.items():
            known=pd.Timestamp(accepted).tz_convert('UTC')+pd.Timedelta(hours=1)
            center=closes.searchsorted(known,side='right')
            if 2<=center<len(closes)-1:
                windows[cik].append((closes[center+1],known,accession,reported,cik))
    manifest={};coverage=[]
    for symbol,original_cik in identities.items():
        for date in decisions:
            cik='0001841666' if symbol=='APA.US' and date>=pd.Timestamp('2021-03-02') else original_cik
            cutoff=schedule.at[date,'close'];lower=cutoff-pd.Timedelta(days=90)
            valid=[]
            for event in windows.get(cik,[]):
                end,known,acc,reported,_=event
                if not lower<=known<=end<=cutoff:continue
                if symbol=='APA.US' and date>=pd.Timestamp('2021-03-02') and known<schedule.at[pd.Timestamp('2021-03-02'),'open']:continue
                valid.append(event)
            if not valid:continue
            end,known,acc,reported,_=max(valid,key=lambda w:(w[1],w[2]))
            i=closes.get_loc(end)
            manifest.setdefault(symbol,[]).append(dict(decision=str(date.date()),sessions=[str(d.date()) for d in schedule.index[i-3:i+1]],
                window_close_utc=end.isoformat(),known_at=known.isoformat(),accession=acc,report_date=reported,issuer_cik=cik))
        coverage.append(dict(symbol=symbol,original_cik=original_cik,index_cached=original_cik in records_by_cik,chosen_windows=len(manifest.get(symbol,[]))))
    save(output,dict(manifest=manifest,coverage=coverage,source_hashes=sources,network_requests=0,
        TSLA_identity='Original snapshot CIK missing; restored from existing same-ticker research identity1318605, conditional historical identity',
        missing_filing_is_existing_price_fallback=True,endpoint_convention='Frozen legacy4 surrounding closes,3 close-to-close intervals'))
    return manifest,sources
