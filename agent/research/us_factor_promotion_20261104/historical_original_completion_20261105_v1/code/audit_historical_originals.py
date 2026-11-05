"""Check scenario financial facts against already saved original annual filings.

Missing originals remain unverified. This never substitutes a filing, edits a
signal, downloads data, or grants admission.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from . import historical_filing_parser as original

HERE = Path(__file__).resolve().parent
DATA = Path('/Users/chrise/GitHub/TradingAgents/data/research/equity_pit_20261026_v001')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def audit(scenario, output):
    decisions = json.loads((scenario/'decisions.json').read_text())
    policy = json.loads((HERE/'policy.json').read_text())
    ciks = {m['symbol']:m['cik'] for m in policy['members']}
    rows = {}
    for day, decision in decisions.items():
        for symbol, state in decision['states'].items():
            fact = state['fundamental']
            if fact['status'] != 'AVAILABLE':
                continue
            key = symbol + ':' + fact['accession']
            if key not in rows:
                rows[key] = {'symbol':symbol,'fact':fact,'decision_dates':[]}
            elif rows[key]['fact']['facts_usd'] != fact['facts_usd']:
                raise ValueError('One exact filing has conflicting scenario values')
            rows[key]['decision_dates'].append(day)
    result = {'schema':'us-historical-original-filing-check.v1',
              'actual_checked_at':datetime.now(timezone.utc).isoformat(),
              'scenario_decisions_sha256':sha(scenario/'decisions.json'),
              'auditor_sha256':sha(__file__),'parser_sha256':sha(original.__file__),
              'records':[], 'promotion':'NOT_PROMOTED','orders_enabled':False,
              'limits':'Internal original-document extraction, not an independent provider audit or a recovered historical capture vintage.'}
    for key, row in rows.items():
        f=row['fact'];path=DATA/'originals'/(f['accession']+'.htm')
        record={'symbol':row['symbol'],'accession':f['accession'],'period_end':f['period_end'],
                'decision_dates':row['decision_dates'],'original_path':str(path),
                'source_url':f['filing_url'],'expected_facts_usd':f['facts_usd']}
        if not path.exists():
            record['status']='ORIGINAL_NOT_AVAILABLE_LOCALLY'
        else:
            try:
                receipt_path=Path(str(path)+'.receipt.json')
                receipt=json.loads(receipt_path.read_text())
                record.update(original_sha256=sha(path),receipt_sha256=sha(receipt_path))
                if receipt.get('status',receipt.get('http_status')) != 200 or receipt['sha256']!=sha(path) or receipt['url']!=f['filing_url']:
                    raise ValueError('Original receipt status, bytes, or accession URL mismatch')
                values=original.original_values(path.read_bytes(),ciks[row['symbol']],f['period_end'],f['annual_start'])
                record['extracted']=values
                matches={field:len(values['values'][field])==1 and Decimal(values['values'][field][0])==Decimal(f['facts_usd'][field])
                         for field in ('cfo','income','assets')}
                record['field_matches']=matches
                record['status']='ORIGINAL_THREE_FIELDS_MATCH' if all(matches.values()) else 'ORIGINAL_MISMATCH_OR_EXTRACTION_UNRESOLVED'
            except (ValueError,KeyError,OSError) as exc:
                record.update(status='ORIGINAL_CHECK_ERROR',error=f'{type(exc).__name__}: {exc}')
        result['records'].append(record)
    result['unique_annual_filing_count']=len(rows)
    result['original_filings_matched']=sum(r['status']=='ORIGINAL_THREE_FIELDS_MATCH' for r in result['records'])
    result['verified_filing_fields']=3*result['original_filings_matched']
    result['available_member_decisions_verified']=sum(len(r['decision_dates']) for r in result['records'] if r['status']=='ORIGINAL_THREE_FIELDS_MATCH')
    result['unresolved_available_member_decisions']=sum(len(r['decision_dates']) for r in result['records'] if r['status']!='ORIGINAL_THREE_FIELDS_MATCH')
    result['unresolved_original_filings']=len(rows)-result['original_filings_matched']
    with output.open('x') as handle:
        json.dump(result,handle,indent=2,ensure_ascii=False);handle.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='records'},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scenario',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();audit(args.scenario.resolve(),args.output.resolve())
