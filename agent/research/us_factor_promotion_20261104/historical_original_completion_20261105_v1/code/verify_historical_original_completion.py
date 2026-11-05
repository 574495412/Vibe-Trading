"""Independently verify SEC envelopes, byte slices, clocks and original facts."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from lxml import etree

HERE=Path(__file__).resolve().parent
DATA=Path('/Users/chrise/GitHub/TradingAgents/data/research/equity_pit_20261026_v001')


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def localname(tag):return tag.rsplit('}',1)[-1].rsplit(':',1)[-1].lower() if isinstance(tag,str) else ''
def txt(node):return ''.join(node.itertext()).strip()


def independent_values(payload,cik,period,start):
    """lxml HTML tree, independently select entity-wide USD period contexts."""
    root=etree.HTML(payload)
    if root is None:raise ValueError('Unparseable annual primary document')
    namespace=root.attrib.get('xmlns:us-gaap','')
    if not re.fullmatch(r'https?://fasb.org/us-gaap/\d{4}(?:-\d{2}-\d{2})?',namespace):
        raise ValueError('Unknown GAAP namespace')
    contexts={};units=set()
    for node in root.iter():
        kind=localname(node.tag)
        if kind=='context':
            children=list(node.iter())
            if any(localname(c.tag) in ('explicitmember','typedmember') for c in children):continue
            ids=[c for c in children if localname(c.tag)=='identifier']
            if len(ids)!=1 or txt(ids[0]).zfill(10)!=cik or ids[0].attrib.get('scheme','').rstrip('/')!='http://www.sec.gov/CIK':continue
            begin=[txt(c) for c in children if localname(c.tag)=='startdate']
            end=[txt(c) for c in children if localname(c.tag) in ('enddate','instant')]
            if end!=[period] or (begin and begin!=[start]):continue
            contexts[node.attrib['id']]='duration' if begin else 'instant'
        elif kind=='unit':
            measure=[txt(c) for c in node.iter() if localname(c.tag)=='measure']
            if measure==['iso4217:USD'] and not any(localname(c.tag)=='divide' for c in node.iter()):units.add(node.attrib['id'])
    names={'NetCashProvidedByUsedInOperatingActivities':'cfo','NetIncomeLoss':'income','Assets':'assets'}
    values={field:set() for field in names.values()}
    for node in root.iter():
        if localname(node.tag)!='nonfraction':continue
        qualified=node.attrib.get('name','')
        if not qualified.startswith('us-gaap:') or qualified.split(':',1)[1] not in names:continue
        field=names[qualified.split(':',1)[1]]
        if node.attrib.get('unitref') not in units:continue
        required='instant' if field=='assets' else 'duration'
        if contexts.get(node.attrib.get('contextref'))!=required or node.attrib.get('xsi:nil','').lower() in ('1','true'):continue
        transform=node.attrib.get('format','').split(':')[-1].lower()
        text=re.sub(r'[\s,]','',txt(node))
        if transform in ('numdash','zerodash') and text in ('-','—','–'):text='0'
        elif transform=='numwordsen' and text.lower() in ('no','none','zero'):text='0'
        elif transform not in ('','numdotdecimal','num-dot-decimal'):raise ValueError('Unsupported numeric transform')
        amount=Decimal(text)*(Decimal(10)**int(node.attrib.get('scale','0')))
        if node.attrib.get('sign')=='-':amount=-amount
        if not amount.is_finite():raise ValueError('Nonfinite original financial value')
        values[field].add(amount)
    if any(len(v)!=1 for v in values.values()):raise ValueError('Missing or conflicting independent original extraction')
    return {k:str(next(iter(v))) for k,v in values.items()}


def verify(folder, output_name='verification.json'):
    registration=read(folder/'registration.json')
    captured_script = folder/'source_layout_fix/complete_historical_originals.py.before'
    if not captured_script.exists():
        captured_script = HERE/'complete_historical_originals.py'
    if sha(captured_script)!=registration['script_sha256']:
        raise ValueError('Acquisition script changed after registration')
    frozen_parser=folder/'source_layout_fix/original_filing_audit.py.before'
    if frozen_parser.exists() and sha(frozen_parser)!=sha(HERE/'historical_filing_parser.py'):
        raise ValueError('Historical-only parser differs from the enhanced capture parser')
    if 'historical_parser_sha256' in registration and sha(HERE/'historical_filing_parser.py')!=registration['historical_parser_sha256']:
        raise ValueError('Registered historical parser changed')
    prior=read(HERE/'historical_execution_20261105_v1/original_filing_check_v2.json')
    if sha(HERE/'historical_execution_20261105_v1/original_filing_check_v2.json')!=registration['source_audit_sha256']:
        raise ValueError('Prior audit changed')
    needed={r['accession']:r for r in prior['records'] if r['status']!='ORIGINAL_THREE_FIELDS_MATCH'}
    filings={r['accessionNumber']:r for r in read(DATA/'filings.json')}
    ciks={m['symbol']:m['cik'] for m in read(HERE/'policy.json')['members']}
    decisions=read(HERE/'historical_execution_20261105_v1/decisions.json')
    records=[]
    for accession,row in needed.items():
        receipt=read(folder/accession/'receipt.json')
        result={'accession':accession,'symbol':row['symbol'],'decision_dates':row['decision_dates']}
        if receipt['status']!='ORIGINAL_FIELDS_MATCH':
            result.update(status='UNRESOLVED',capture_status=receipt['status']);records.append(result);continue
        parent=Path(receipt['parent_path']);original=Path(receipt['original_path'])
        if sha(parent)!=receipt['parent_sha256'] or sha(original)!=receipt['original_sha256']:
            raise ValueError('Source content changed')
        raw=parent.read_bytes();payload=original.read_bytes()
        if raw[receipt['source_start']:receipt['source_end']]!=payload:
            raise ValueError('Extracted original differs from exact parent byte range')
        header=raw.split(b'<DOCUMENT>',1)[0]
        def get(pattern):
            match=re.search(pattern,header)
            if match is None:raise ValueError('Required SEC header field missing')
            return match.group(1).decode('ascii').strip()
        if get(rb'ACCESSION NUMBER:\s*([^\r\n]+)')!=accession:raise ValueError('Wrong accession')
        if get(rb'CENTRAL INDEX KEY:\s*(\d+)').zfill(10)!=ciks[row['symbol']]:raise ValueError('Wrong CIK')
        if get(rb'CONFORMED PERIOD OF REPORT:\s*(\d+)')!=row['period_end'].replace('-',''):raise ValueError('Wrong report period')
        if get(rb'CONFORMED SUBMISSION TYPE:\s*([^\r\n]+)')!='10-K':raise ValueError('Wrong form')
        accepted=datetime.strptime(get(rb'<ACCEPTANCE-DATETIME>(\d+)'),'%Y%m%d%H%M%S').replace(tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
        api=datetime.fromisoformat(filings[accession]['accepted_at_utc'])
        if accepted!=api:raise ValueError('Original SEC acceptance differs from saved API clock')
        selected=decisions[row['decision_dates'][0]]['states'][row['symbol']]['fundamental']
        values=independent_values(payload,ciks[row['symbol']],row['period_end'],selected['annual_start'])
        if any(Decimal(values[k])!=Decimal(row['expected_facts_usd'][k]) for k in values):
            raise ValueError('Independent original values disagree with consumed inputs')
        for day in row['decision_dates']:
            f=decisions[day]['states'][row['symbol']]['fundamental']
            if datetime.fromisoformat(f['filing_available_at_utc'])!=accepted+timedelta(hours=1):
                raise ValueError('Historical factor availability does not match source plus fixed delay')
        result.update(status='VERIFIED_ORIGINAL_ENVELOPE_AND_VALUES',accepted_at_utc=accepted.isoformat(),
                      period_end=row['period_end'],original_sha256=sha(original),parent_sha256=sha(parent),
                      independent_values_usd=values,source_url=receipt['complete_submission_url'])
        records.append(result)
    new=[r for r in records if r['status']=='VERIFIED_ORIGINAL_ENVELOPE_AND_VALUES']
    result={'actual_checked_at':datetime.now(timezone.utc).isoformat(),'verifier_sha256':sha(__file__),
            'prior_audit_sha256':registration['source_audit_sha256'],'records':records,
            'new_original_filings_verified':len(new),'remaining_missing_originals':len(needed)-len(new),
            'total_unique_annual_filings':prior['unique_annual_filing_count'],
            'combined_original_filings_verified':prior['original_filings_matched']+len(new),
            'combined_verified_financial_fields':prior['verified_filing_fields']+len(new)*3,
            'combined_available_member_decisions_verified':prior['available_member_decisions_verified']+sum(len(r['decision_dates']) for r in new),
            'unknown_member_decisions_preserved':sum(state['fundamental']['status']!='AVAILABLE'
                for decision in decisions.values() for state in decision['states'].values()),
            'unseen_oos_or_forward_results_created':False,'promotion':'NOT_PROMOTED','orders_enabled':False,
            'limits':['Internal two-parser consistency on original SEC public sources, not third-party audit.',
                      'Original filings downloaded now, not historical receipt/decision records.',
                      'No correction to frozen strategy inputs or returns is made by this evidence supplement.']}
    with (folder/output_name).open('x') as handle:json.dump(result,handle,indent=2);handle.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('records','limits')},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('folder',type=Path)
    parser.add_argument('--output-name',default='verification.json')
    args=parser.parse_args()
    if Path(args.output_name).name!=args.output_name:raise ValueError('Output must be a basename')
    verify(args.folder.resolve(),args.output_name)
