"""Reconcile retained original cover DEI share facts, including class contexts."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
import hashlib
import json
from lxml import html

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'broad_universe_source_audit_20261105_v1'


def local(tag):
    return str(tag).split('}')[-1].split(':')[-1].lower()


def text(node):
    parts = [node.text or '']
    for child in node:
        if local(child.tag) != 'exclude': parts.append(text(child))
        parts.append(child.tail or '')
    return ''.join(parts)


def parse(body):
    root = html.fromstring(body); contexts, units, facts = {}, {}, []
    for node in root.iter():
        if local(node.tag) == 'context':
            data = {'instant': None, 'identifiers': [], 'dimensions': []}
            for child in node.iter():
                k = local(child.tag)
                if k == 'instant': data['instant'] = ' '.join(child.text_content().split())
                if k == 'identifier': data['identifiers'].append(' '.join(child.text_content().split()))
                if k in ['explicitmember', 'typedmember']:
                    data['dimensions'].append({'axis': child.attrib.get('dimension'), 'member': ' '.join(child.text_content().split())})
            contexts[node.attrib.get('id')] = data
        if local(node.tag) == 'unit':
            units[node.attrib.get('id')] = [c.text_content().strip() for c in node.iter() if local(c.tag) == 'measure']
    for node in root.iter():
        if node.attrib.get('name', '').lower() != 'dei:entitycommonstocksharesoutstanding': continue
        raw = text(node); attrs = dict(node.attrib); reason = None; value = None
        transform = local(attrs.get('format', ''))
        try:
            if transform not in ['', 'num-dot-decimal', 'numdotdecimal']: raise ValueError('unsupported_numeric_transform')
            if attrs.get('xsi:nil') == 'true': raise ValueError('nil')
            number = Decimal(''.join(raw.split()).replace(',', '')) * (Decimal(10) ** int(attrs.get('scale', '0')))
            if attrs.get('sign') == '-': number = -number
            if not number.is_finite(): raise ValueError('nonfinite')
            value = str(number)
        except (ValueError, InvalidOperation) as exc:
            reason = str(exc)
        context = contexts.get(attrs.get('contextref'))
        unit = units.get(attrs.get('unitref'))
        facts.append({'value': value, 'raw': raw, 'parse_error': reason, 'attributes': attrs,
                      'context': context, 'unit_measures': unit})
    return facts


def run():
    plan = json.loads((HERE / 'original_cover_plan.json').read_text())
    results, counts = [], Counter()
    for job in plan['jobs']:
        path = Path(job['file']); body = path.read_bytes()
        assert hashlib.sha256(body).hexdigest() == job['sha256']
        facts = parse(body)
        companyfacts = json.loads((SOURCE / 'sec_raw' / job['cik'] / 'companyfacts.json').read_text())
        reported = companyfacts['facts'].get('dei', {}).get('EntityCommonStockSharesOutstanding', {}).get('units', {}).get('shares', [])
        comparisons = []
        for fact in facts:
            context = fact['context']
            if context is None or fact['parse_error'] is not None:
                status = 'UNKNOWN_PARSE_OR_CONTEXT'
            elif context['dimensions']:
                status = 'DIMENSIONED_CLASS_FACT_NOT_ENTITYWIDE'
            elif fact['unit_measures'] != ['shares'] and fact['unit_measures'] != ['xbrli:shares']:
                status = 'UNKNOWN_UNIT'
            elif not context['identifiers'] or any(c.lstrip('0') != job['cik'].lstrip('0') for c in context['identifiers']):
                status = 'UNKNOWN_ENTITY'
            else:
                matches = [r for r in reported if r.get('accn') == job['accession'] and r.get('end') == context['instant']]
                values = {Decimal(str(r['val'])) for r in matches}
                status = ('EXACT_ORIGINAL_ENTITYWIDE_MATCH' if values == {Decimal(fact['value'])} else
                          'MISSING_API_POINT' if not matches else 'CONFLICT_WITH_API')
            counts[status] += 1
            comparisons.append({'status': status, 'fact': fact})
        counts['original_filings_checked'] += 1
        if not facts: counts['no_inline_DEI_shares'] += 1
        results.append({**job, 'facts': comparisons})
        if len(results) % 100 == 0: print({'original_covers_checked': len(results)}, flush=True)
    result = {'status': 'ORIGINAL_ANCHOR_COVER_DIAGNOSTIC', 'created_at_utc': datetime.now(timezone.utc).isoformat(),
              'counts': dict(counts), 'results': results, 'scope': plan['scope'],
              'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'all_historical_share_observations_originally_authenticated': False, 'orders_enabled': False}
    with (HERE / 'original_cover_check.json').open('x') as f: json.dump(result, f, indent=2); f.write('\n')
    print(dict(counts))


if __name__ == '__main__': run()
