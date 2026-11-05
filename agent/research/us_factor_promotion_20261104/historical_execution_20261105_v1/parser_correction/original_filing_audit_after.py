"""Verify frozen NEGACCR inputs against original filings without changing signals.

Current companyfacts is compared to exact-accession, entity-wide original iXBRL.
Nonfinancial amendments are inspected separately; no silent fallback is allowed.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import time

# This research directory also contains signal.py; do not shadow stdlib signal
# when third-party libraries import subprocess during direct script execution.
if __name__ == '__main__' and sys.path and Path(sys.path[0]).resolve() == Path(__file__).resolve().parent:
    sys.path.pop(0)

from bs4 import BeautifulSoup
import requests

HERE = Path(__file__).resolve().parent
CACHE = Path('/Users/chrise/GitHub/TradingAgents/data/research/equity_pit_20261026_v001/originals')
TAGS = {'cfo': 'NetCashProvidedByUsedInOperatingActivities', 'income': 'NetIncomeLoss', 'assets': 'Assets'}


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    with Path(path).open('x') as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write('\n')


def original_values(raw, cik, end, start):
    """Reject another entity, dimensions, wrong periods/units, nil, unknown formats."""
    soup = BeautifulSoup(raw, 'html.parser')
    contexts, units, records, rejected = {}, set(), {field: [] for field in TAGS}, []
    root = soup.find(attrs={'xmlns:us-gaap': True})
    namespace = root['xmlns:us-gaap'] if root is not None else ''
    # Older official FASB namespaces include a date, e.g. 2021-01-31.
    # Keep the exact authority/path check; this does not certify taxonomy content.
    if not re.fullmatch(r'https?://fasb.org/us-gaap/\d{4}(?:-\d{2}-\d{2})?', namespace):
        raise ValueError('Original document does not declare the expected US GAAP namespace')
    version = namespace.rsplit('/', 1)[-1]
    if len(version) > 4:
        datetime.strptime(version, '%Y-%m-%d')
    for context in soup.find_all(re.compile(r'(^|:)context$', re.I)):
        if context.find(re.compile(r'(^|:)(explicitmember|typedmember)$', re.I)):
            continue
        identifier = context.find(re.compile(r'(^|:)identifier$', re.I))
        if identifier is None or identifier.get_text().strip().zfill(10) != str(cik).zfill(10):
            continue
        if identifier.get('scheme', '').rstrip('/') != 'http://www.sec.gov/CIK':
            continue
        first = context.find(re.compile(r'(^|:)startdate$', re.I))
        last = context.find(re.compile(r'(^|:)(enddate|instant)$', re.I))
        if last is None or last.get_text().strip() != end:
            continue
        first = first.get_text().strip() if first else None
        if first is not None and first != start:
            continue
        contexts[context.get('id')] = first
    for unit in soup.find_all(re.compile(r'(^|:)unit$', re.I)):
        measure = unit.find_all(re.compile(r'(^|:)measure$', re.I))
        if len(measure) == 1 and measure[0].get_text().strip() == 'iso4217:USD' and not unit.find(re.compile(r'(^|:)divide$', re.I)):
            units.add(unit.get('id'))
    for node in soup.find_all(re.compile(r'(^|:)nonfraction$', re.I)):
        name = node.get('name', '')
        field = next((key for key, tag in TAGS.items() if name == 'us-gaap:' + tag), None)
        context = node.get('contextref')
        if field is None or context not in contexts or node.get('unitref') not in units:
            continue
        if (field == 'assets') != (contexts[context] is None):
            continue
        if node.get('xsi:nil', '').lower() in ('true', '1'):
            rejected.append({'field': field, 'reason': 'nil'})
            continue
        transform = node.get('format', '').split(':')[-1].lower()
        text = node.get_text().replace('\xa0', '').replace(' ', '').replace(',', '').strip()
        if transform in ('numdash', 'zerodash') and text in ('-', '—', '–'):
            text = '0'
        elif transform == 'numwordsen' and text.lower() in ('no', 'none', 'zero'):
            text = '0'
        elif transform not in ('', 'numdotdecimal', 'num-dot-decimal'):
            rejected.append({'field': field, 'reason': 'unsupported_format', 'format': transform})
            continue
        try:
            value = Decimal(text) * Decimal(10) ** int(node.get('scale', '0'))
        except (InvalidOperation, ValueError):
            rejected.append({'field': field, 'reason': 'invalid_numeric'})
            continue
        if not value.is_finite() or node.get('sign', '') not in ('', '-'):
            rejected.append({'field': field, 'reason': 'invalid_sign_or_nonfinite'})
            continue
        if node.get('sign') == '-':
            value = -value
        records[field].append({'value': str(value), 'context': context, 'start': contexts[context],
                               'end': end, 'format': transform, 'scale': node.get('scale', '0'),
                               'sign': node.get('sign', ''), 'tag': name})
    return {'values': {field: sorted({row['value'] for row in rows}, key=Decimal) for field, rows in records.items()},
            'records': records, 'rejected': rejected, 'entity_cik': str(cik).zfill(10)}


def acquire(accession, url, raw):
    destination = raw / (accession + '.htm')
    cached = CACHE / destination.name
    receipt_path = Path(str(cached) + '.receipt.json')
    if cached.exists() and receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        if receipt['status'] != 200 or sha(cached) != receipt['sha256'] or receipt['url'] != url:
            raise ValueError('Cached original filing receipt does not match')
        shutil.copyfile(cached, destination)
        return {'status': 'AVAILABLE', 'file': str(destination), 'sha256': sha(destination),
                'source': 'verified_existing_original', 'original_receipt': receipt,
                'reviewed_at': utc(), 'url': url}
    began = utc()
    try:
        response = requests.get(url, headers={'User-Agent': 'Vibe-Trading OriginalFilingResearch (public SEC data)'}, timeout=(10, 35))
        destination.write_bytes(response.content)
        return {'status': 'AVAILABLE' if response.status_code == 200 else 'HTTP_ERROR',
                'file': str(destination), 'sha256': sha(destination), 'http_status': response.status_code,
                'bytes': len(response.content), 'url': url, 'requested_at': began, 'received_at': utc(),
                'source': 'direct_SEC_archive'}
    except requests.RequestException as error:
        return {'status': 'CAPTURE_ERROR', 'url': url, 'requested_at': began, 'received_at': utc(),
                'error': type(error).__name__}
    finally:
        time.sleep(.2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    snapshot, out = args.snapshot.resolve(), args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    raw = out / 'raw'
    raw.mkdir()
    frozen = json.loads((snapshot / 'signal.json').read_text())
    policy = json.loads((snapshot / 'policy.json').read_text())
    manifest = json.loads((snapshot / 'capture.json').read_text())
    for record in manifest['records'].values():
        path = snapshot / 'raw' / record['file']
        if record['status'] == 'captured' and sha(path) != record['sha256']:
            raise ValueError('Frozen source bytes changed')
    registration = {'actual_registered_at': utc(), 'snapshot': str(snapshot),
                    'sources': {str(p): sha(p) for p in [snapshot / 'signal.json', snapshot / 'policy.json', snapshot / 'capture.json', Path(__file__)]},
                    'fields': TAGS, 'scope': 'Exact current accession, period, CIK and dimensionless USD original values; not a return evaluation or full historical vintage certification.',
                    'amendment_review': 'A nonfinancial amendment is evidence for a future explicit policy review; frozen UNKNOWN and weights stay unchanged.',
                    'orders_enabled': False, 'promotion': 'NOT_PROMOTED'}
    write(out / 'registration.json', registration)
    rows = []
    captures = {}
    for symbol, member in frozen['members'].items():
        f = member['fundamental']
        accession = f['accession']
        receipt = acquire(accession, f['filing_url'], raw)
        captures[accession] = receipt
        row = {'symbol': symbol, 'accession': accession, 'frozen_status': f['status'],
               'source': receipt, 'fundamental_eligible': f['status'] == 'AVAILABLE',
               'reference_weight_eligible': member['eligible_for_reference_weights']}
        if receipt['status'] == 'AVAILABLE' and f['status'] == 'AVAILABLE':
            try:
                parsed = original_values(Path(receipt['file']).read_text(errors='replace'), member['cik'], f['period_end'], f['annual_start'])
                row['original_extraction'] = parsed
                row['comparison'] = {key: {'expected': f['facts_usd'][key], 'original': parsed['values'][key],
                                           'exact_match': {Decimal(v) for v in parsed['values'][key]} == {Decimal(f['facts_usd'][key])}}
                                     for key in TAGS}
                row['status'] = 'PASS' if all(item['exact_match'] for item in row['comparison'].values()) else 'ORIGINAL_VALUE_MISMATCH_OR_MISSING'
            except Exception as error:
                row.update(status='PARSE_ERROR', error=f'{type(error).__name__}: {error}')
        elif f['status'] != 'AVAILABLE':
            row.update(status='FROZEN_UNKNOWN_PRESERVED', reason=f['reason'])
        else:
            row['status'] = 'ORIGINAL_UNAVAILABLE'
        rows.append(row)
        print(json.dumps({'symbol': symbol, 'status': row['status'], 'source_status': receipt['status']}), flush=True)
    write(out / 'capture_manifest.json', captures)
    write(out / 'current_inputs_audit.json', {'actual_completed_at': utc(), 'rows': rows,
          'available_fundamentals': sum(row['fundamental_eligible'] for row in rows),
          'exact_original_matches': sum(row['status'] == 'PASS' for row in rows),
          'all_available_inputs_verified': all(row['status'] == 'PASS' for row in rows if row['fundamental_eligible']),
          'frozen_signal_unchanged': sha(snapshot / 'signal.json') == registration['sources'][str(snapshot / 'signal.json')],
          'orders_enabled': False, 'promotion': 'NOT_PROMOTED'})
    return 0 if all(row['status'] == 'PASS' for row in rows if row['fundamental_eligible']) else 2


if __name__ == '__main__':
    raise SystemExit(main())
