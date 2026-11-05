"""Freeze and build two seasonal quarterly-change inputs, without portfolios."""
from collections import Counter
from datetime import datetime, timezone
from .readiness_v2 import HERE, PREVIOUS, read, save, sha
from .factors import FORMULAS, compute


def register():
    old = read(HERE / 'readiness_plan_v2.json')
    sources = [HERE / n for n in ['readiness_plan_v2.json', 'readiness_summary_v2.json', 'references/receipts.json']]
    sources += sorted((HERE / 'readiness_issuers_v2').glob('*.json'))
    sources += [PREVIOUS / 'screen_completion.json', PREVIOUS / 'formation/decisions.json']
    save(HERE / 'factor_protocol.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'FROZEN_QUARTERLY_INPUTS_BEFORE_FEATURE_CALCULATION_OR_NEW_RETURNS',
        'history_seen': 'Previous23combination outcomes and same-report quarterly field coverage seen; noEQ/SQfeatures, rankings, target portfolios or account results computed.',
        'formulas': FORMULAS, 'hypothesized_direction': 'Higher quarterly change hypothesized better; not alpha evidence.',
        'issuer_members': old['issuer_members'], 'issuer_sectors': old['issuer_sectors'],
        'unlinked_labels_retained': old['unlinked_labels_retained'],
        'selection': old['selection'], 'freshness': old['freshness'],
        'same_filing': 'Current and year-ago75-105day quarters and current positive assets from the same selected accession. NI must have verified parent label. No YTD substitution, zero fill, Q4 synthesis or fallback to an older complete report.',
        'economic_scope': 'Seasonal dollar profit/revenue changes scaled by current assets. Negative profit and improvements from a loss retained. Not organic growth, analyst surprise or exact academic EarningsSurprise/RevenueSurprise replication.',
        'diagnostics': 'Coverage including all500issuers, missingness by sector/date, same-mask within-fixed2022sector ranks withminimum10issuers; correlations with existingQ,C,M12 and betweenEQ/SQ. No return labels.',
        'sources': {str(p): sha(p) for p in sources},
        'code': {str(HERE / n): sha(HERE / n) for n in ['build.py', 'factors.py', 'test_quarters.py']},
        'new_strategy_candidates': 0, 'new_portfolio_returns_computed': False, 'orders_enabled': False})


def run():
    p = read(HERE / 'factor_protocol.json')
    assert all(sha(path) == digest for path, digest in (p['sources'] | p['code']).items())
    dates = read(PREVIOUS / 'formation/decisions.json')
    output = {day: {} for day in dates}; counts = Counter()
    for cik, symbols in p['issuer_members'].items():
        source = read(HERE / 'readiness_issuers_v2' / (cik + '.json'))
        for day, state in source['states'].items():
            accession = state.get('accession')
            record = source['filings'].get(accession)
            values = compute(record, state) if record else dict.fromkeys(FORMULAS)
            output[day][cik] = {'symbols': symbols, 'sector': p['issuer_sectors'][cik],
                'accession': accession, 'period_end': record['filing']['reportDate'] if record else None,
                'available_at': record['filing']['available_at'] if record else None,
                'values': values, 'source_state': state, 'independent_original_quarter_authentication': False}
            counts.update({key: value is not None for key, value in values.items()})
    for day in dates:
        for symbol in p['unlinked_labels_retained']:
            output[day]['UNLINKED:' + symbol] = {'symbols': [symbol], 'sector': None, 'accession': None,
                'values': dict.fromkeys(FORMULAS), 'source_state': {'status': 'UNKNOWN', 'reason': 'unlinked_issuer'}}
    save(HERE / 'features.json', output)
    save(HERE / 'build_receipt.json', {'built_at_utc': datetime.now(timezone.utc).isoformat(),
        'protocol_sha256': sha(HERE / 'factor_protocol.json'), 'features_sha256': sha(HERE / 'features.json'),
        'counts': dict(counts), 'issuer_decision_denominator': len(dates) * 500,
        'new_factor_inputs': 2, 'new_strategy_candidates': 0, 'new_portfolio_returns_computed': False,
        'orders_enabled': False})
    print(dict(counts))


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['register']: register()
    elif sys.argv[1:] == ['run']: run()
    else: raise SystemExit('Use register, then run.')
