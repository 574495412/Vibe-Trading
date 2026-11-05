"""Acquire public complete SEC submissions for missing exact annual accessions.

Each accession is attempted once per output directory. HTTP failures and their
bytes are retained. No credentials, access-control bypass, or signal changes.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import time

import requests

from .historical_filing_parser import original_values

HERE=Path(__file__).resolve().parent
AUDIT=HERE/'historical_execution_20261105_v1/original_filing_check_v2.json'
EXTRACTOR=Path('/Users/chrise/GitHub/TradingAgents/tradingagents/research/equities/arelle_review.py')


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def save(path,value):
    with path.open('x') as handle:json.dump(value,handle,indent=2,ensure_ascii=False);handle.write('\n')


def acquire(row,output,ciks,extractor):
    accession=row['accession'];folder=output/accession;folder.mkdir(exist_ok=False)
    raw=folder/'raw';raw.mkdir()
    url=row['source_url'].rsplit('/',1)[0]+'/'+accession+'.txt'
    filename=row['source_url'].rsplit('/',1)[1]
    record={'symbol':row['symbol'],'accession':accession,'period_end':row['period_end'],
            'primary_document_url':row['source_url'],'complete_submission_url':url,
            'requested_at':now(),'status':'UNKNOWN','expected_facts_usd':row['expected_facts_usd']}
    try:
        time.sleep(.3)
        response=requests.get(url,headers={'User-Agent':'Vibe-Trading/EquityResearch (public financial research)'},timeout=(15,50))
        path=raw/'submission.txt';path.write_bytes(response.content)
        record.update(received_at=now(),http_status=response.status_code,bytes=len(response.content),
                      parent_path=str(path),parent_sha256=sha(path))
        if response.status_code!=200:
            record['status']='HTTP_ERROR'
        else:
            docs=extractor.extract_documents(response.content)
            if filename not in docs:raise ValueError('Expected exact annual primary document absent')
            doc=docs[filename];payload=doc['bytes']
            if response.content[doc['source_start']:doc['source_end']]!=payload:raise ValueError('Byte extraction mismatch')
            path=raw/filename;path.write_bytes(payload)
            states=json.loads((HERE/'historical_execution_20261105_v1/decisions.json').read_text())
            selected=[s['states'][row['symbol']]['fundamental'] for s in states.values()
                      if s['states'][row['symbol']]['fundamental'].get('accession')==accession and
                      s['states'][row['symbol']]['fundamental']['status']=='AVAILABLE'][0]
            result=original_values(payload,ciks[row['symbol']],row['period_end'],selected['annual_start'])
            from decimal import Decimal
            matches={field:len(result['values'][field])==1 and Decimal(result['values'][field][0])==Decimal(row['expected_facts_usd'][field])
                     for field in ('cfo','income','assets')}
            record.update(original_path=str(path),original_sha256=sha(path),
                          source_start=doc['source_start'],source_end=doc['source_end'],
                          framing_removed=doc['framing_removed'],extracted=result,field_matches=matches,
                          status='ORIGINAL_FIELDS_MATCH' if all(matches.values()) else 'MISMATCH_OR_EXTRACTION_UNRESOLVED')
    except (requests.RequestException,ValueError,KeyError,IndexError) as exc:
        record.update(status='CAPTURE_OR_EXTRACTION_ERROR',error=f'{type(exc).__name__}: {exc}',received_at=now())
    save(folder/'receipt.json',record)
    print(json.dumps({k:record.get(k) for k in ('symbol','accession','http_status','bytes','status','error')}),flush=True)
    return record


def main(output,probe):
    output.mkdir(parents=True,exist_ok=True)
    rows=[r for r in json.loads(AUDIT.read_text())['records'] if r['status']!='ORIGINAL_THREE_FIELDS_MATCH']
    if not (output/'registration.json').exists():
        save(output/'registration.json',{'actual_registered_at':now(),'source_audit_sha256':sha(AUDIT),
            'script_sha256':sha(__file__),'extractor_sha256':sha(EXTRACTOR),
            'historical_parser_sha256':sha(HERE/'historical_filing_parser.py'),
            'scope':'18 missing exact-accession original annual filings; no changes to scenario inputs or returns',
            'github_discovery':{'queries':['"coin-20211231" site:github.com','"crsp-20221231" site:github.com'],
                'result':'Focused searches yielded no relevant downloadable original filing; unrelated returned repositories were not downloaded or executed.'},
            'prioritized_sources':['saved originals','GitHub exact-document discovery','public SEC complete-submission archive','issuer annual-report archive'],
            'promotion':'NOT_PROMOTED','orders_enabled':False})
    rows=[r for r in rows if not (output/r['accession']).exists()]
    if probe:
        chosen={}
        for r in rows:chosen.setdefault(r['symbol'],r)
        rows=list(chosen.values())
    policy=json.loads((HERE/'policy.json').read_text());ciks={m['symbol']:m['cik'] for m in policy['members']}
    spec=importlib.util.spec_from_file_location('frozen_sec_sgml_extractor',EXTRACTOR)
    extractor=importlib.util.module_from_spec(spec);spec.loader.exec_module(extractor)
    with ThreadPoolExecutor(max_workers=2) as pool:
        records=list(pool.map(lambda row:acquire(row,output,ciks,extractor),rows))
    batch='batch_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json'
    save(output/batch,{'actual_completed_at':now(),'records':records,'orders_enabled':False,'promotion':'NOT_PROMOTED'})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--probe',action='store_true')
    args=parser.parse_args();main(args.output.resolve(),args.probe)
