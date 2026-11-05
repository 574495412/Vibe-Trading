"""Audit same-accession annual comparatives without reading strategy returns."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
import json

from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / 'factor_quality_upgrade_20261105_v1/results/decisions.json'
DATA = Path('/Users/chrise/GitHub/TradingAgents/data/research/equity_pit_20261026_v001')


def extract(gaap, tag, accession, end, *, instant=False, start=None):
    """USD only; identical duplicate facts allowed, ambiguous facts never filled."""
    choices = {}
    for row in gaap.get(tag, {}).get('units', {}).get('USD', []):
        if row.get('accn') != accession or row.get('end') != end:
            continue
        beginning = row.get('start')
        if instant:
            if beginning is not None:
                continue
        else:
            if not beginning or not 330 <= (datetime.fromisoformat(end) - datetime.fromisoformat(beginning)).days + 1 <= 400:
                continue
            if start is not None and beginning != start:
                continue
        value = D(str(row['val']))
        if value.is_finite():
            choices.setdefault((beginning, value), []).append(row)
    if len(choices) != 1:
        return {'status': 'UNKNOWN', 'reason': 'missing' if not choices else 'conflicting', 'distinct_choices': len(choices)}
    (beginning, value), rows = next(iter(choices.items()))
    return {'status': 'AVAILABLE', 'value': str(value), 'start': beginning, 'end': end,
            'accession': accession, 'tag': tag, 'unit': 'USD', 'source_rows': rows}


def audit():
    old = h.read(PRIOR)
    policy = h.read(h.HERE / 'policy.json')
    members = {m['symbol']: m for m in policy['members']}
    sources = {str(PRIOR): h.sha(PRIOR), str(DATA / 'filings.json'): h.sha(DATA / 'filings.json')}
    facts = {}
    frozen = h.read(HERE.parent / 'factor_combinations_20261105_v1/protocol.json')['sources']
    for symbol, m in members.items():
        path = DATA / 'raw' / ('CIK' + m['cik'] + '-facts.json')
        if h.sha(path) != frozen[str(path)]:
            raise ValueError('Previously admitted SEC source changed: ' + symbol)
        sources[str(path)] = h.sha(path)
        facts[symbol] = h.read(path)['facts']['us-gaap']
    filings = h.read(DATA / 'filings.json')
    cells = {}; counts = Counter(); distinct = set()
    for day, decision in old.items():
        asof = datetime.fromisoformat(decision['original']['asof'])
        cells[day] = {}
        for symbol, state in decision['new']['states'].items():
            f = state['fundamental']; row = {'eligible': state['eligible_for_reference_weights'],
                'prior_quality_state': f, 'fields': {}, 'common_status': 'UNKNOWN'}
            candidates = []
            for filing in filings:
                if filing['cik'] != members[symbol]['cik'] or filing['form'] not in ('10-K', '10-K/A') or not filing.get('reportDate'):
                    continue
                available = datetime.fromisoformat(filing['accepted_at_utc']) + timedelta(hours=1)
                if available <= asof:
                    candidates.append((filing['reportDate'], available, filing['accessionNumber']))
            if not candidates:
                raise ValueError('Missing filing history')
            latest = max(candidates)
            if f.get('accession') and (latest[2] != f['accession'] or latest[1].isoformat() != f['filing_available_at_utc']):
                raise ValueError('Latest filing contract differs: ' + day + '/' + symbol)
            if f['status'] != 'AVAILABLE':
                row['reason'] = f.get('reason', 'quality_unknown')
            else:
                if (asof - latest[1]).days > 550:
                    raise ValueError('Stale quality accepted')
                accession = f['accession']; end = f['period_end']; start = f['annual_start']
                prior_end = (datetime.fromisoformat(start) - timedelta(days=1)).date().isoformat()
                definitions = [('assets', 'Assets', end, True, None),
                    ('previous_assets', 'Assets', prior_end, True, None),
                    ('cfo', 'NetCashProvidedByUsedInOperatingActivities', end, False, start),
                    ('previous_cfo', 'NetCashProvidedByUsedInOperatingActivities', prior_end, False, None),
                    ('income', 'NetIncomeLoss', end, False, start),
                    ('capex_diagnostic', 'PaymentsToAcquirePropertyPlantAndEquipment', end, False, start)]
                row['fields'] = {name: extract(facts[symbol], tag, accession, period, instant=instant, start=beginning)
                    for name, tag, period, instant, beginning in definitions}
                for field in ('assets', 'cfo', 'income'):
                    item = row['fields'][field]
                    if item['status'] != 'AVAILABLE' or D(item['value']) != D(f['facts_usd'][field]):
                        raise ValueError('Prior fact does not reconstruct: ' + day + '/' + symbol + '/' + field)
                missing = [k for k, v in row['fields'].items() if k != 'capex_diagnostic' and v['status'] != 'AVAILABLE']
                if not missing and D(row['fields']['previous_assets']['value']) > 0:
                    row['common_status'] = 'AVAILABLE'
                    distinct.add((symbol, accession))
                else:
                    row['reason'] = 'missing_or_conflicting:' + ','.join(missing) if missing else 'nonpositive_previous_assets'
            counts[row['common_status']] += 1
            if row['eligible'] and row['common_status'] == 'AVAILABLE':
                counts['eligible_common'] += 1
            cells[day][symbol] = row
    result = {'created_at_utc': datetime.now(timezone.utc).isoformat(), 'decisions': len(cells),
        'counts': dict(counts), 'distinct_available_symbol_filings': len(distinct), 'sources': sources,
        'code_sha256': h.sha(Path(__file__)), 'cells': cells,
        'raw_filing_values_independently_verified': False, 'current_capture_vintage': True,
        'same_accession_comparatives_known_only_at_current_filing_availability': True,
        'strategy_returns_read': False, 'orders_enabled': False}
    immutable_json(HERE / 'coverage.json', result)
    print(json.dumps({k: result[k] for k in ('decisions', 'counts', 'distinct_available_symbol_filings')}))


if __name__ == '__main__':
    audit()
