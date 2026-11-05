"""Derive conservative execution/source requirements from frozen intents only."""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from .register import HERE, read, save, sha


def run():
    decisions = read(HERE / 'formation/decisions.json')
    verification = read(HERE / 'formation/verification.json')
    assert verification['status'] == 'PASS_INDEPENDENT_PRICE_FACTOR_AND_TARGET_ARITHMETIC'
    assert verification['decisions_sha256'] == sha(HERE / 'formation/decisions.json')
    names = sorted(next(iter(decisions.values()))['allocations'])
    selected = {name: defaultdict(list) for name in names}
    statements = defaultdict(set)
    for day, record in decisions.items():
        for name, allocation in record['allocations'].items():
            for symbol, weight in allocation['weights'].items():
                if Decimal(weight) > 0:
                    selected[name][symbol].append(day)
            for cik in allocation['selected_issuers']:
                accession = record['issuer_states'][cik].get('financial_accession')
                if accession:
                    statements[cik].add(accession)
    leads = read(HERE.parent / 'broad_price_units_20261105_v1/action_leads.json')['events']
    lifecycle = read(HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json')['events']
    events = []
    for source, rows in [('PRICE_ACTION_LEAD_NOT_LEGAL_PROOF', leads), ('PRIMARY_SELECTED_LIFECYCLE', lifecycle)]:
        for event in rows:
            day = event.get('date', event.get('effective_date'))
            if not '2022-12-30' < day <= '2026-09-30':
                continue
            symbol = event['symbol']
            ever = [n for n in names if symbol in selected[n]]
            before = [d for d, row in decisions.items() if row['execution_session'] < day]
            latest = max(before) if before else None
            latest_names = [n for n in ever if latest and Decimal(decisions[latest]['allocations'][n]['weights'][symbol]) > 0]
            events.append({'symbol': symbol, 'date': day, 'source_kind': source,
                'action_kind': event.get('kind', 'UNREVIEWED_PRICE_FACTOR'),
                'ever_targeted_by': ever, 'latest_prior_target_positive_by': latest_names,
                'latest_prior_formation': latest, 'eligibility_requires_actual_ledger_positions': True,
                'successor': (event.get('consideration') or {}).get('stock'),
                'contingent_rights': (event.get('consideration') or {}).get('contingent_rights', [])})
    output = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'SOURCE_AND_EXECUTION_REQUIREMENTS_NOT_FILLS',
        'decisions_sha256': verification['decisions_sha256'], 'code_sha256': sha(__file__),
        'strategies': {n: {'symbols_ever_targeted': sorted(selected[n]),
            'security_count': len(selected[n]), 'target_dates_by_symbol': dict(selected[n])} for n in names},
        'security_union': sorted(set().union(*(set(v) for v in selected.values()))),
        'selected_annual_accessions_by_cik': {c: sorted(v) for c, v in statements.items()},
        'events': events,
        'requirements': ['Retain all historical500 issuer status records; do not replace missing securities.',
            'Event relevance above is conservative. Actual eligibility is holdings before legal event, not target weights.',
            'Validate ordinary dividend ex dates, unadjusted per-share amounts and payment dates.',
            'Price factors do not establish legal split ratios or security entitlements.',
            'Successor holdings need their own price, dividend, and subsequent action history.',
            'Retain unresolved cash-in-lieu and contingent assets separately; no invented zero valuation.',
            'Inspect original annual statement provenance for inputs used; selected accessions are not an exhaustive dependency list for annual changes.'],
        'prices_or_economic_returns_loaded': False, 'orders_enabled': False}
    save(HERE / 'execution_requirements.json', output)
    print({'security_union': len(output['security_union']), 'selected_annual_accessions': sum(map(len, statements.values())),
        'events': len(events), 'latest_target_relevant_events': sum(bool(e['latest_prior_target_positive_by']) for e in events),
        'per_strategy_symbols': {n: len(selected[n]) for n in names}})
    for e in events:
        if e['latest_prior_target_positive_by']:
            print({k: e[k] for k in ['symbol', 'date', 'action_kind', 'latest_prior_target_positive_by']})


if __name__ == '__main__':
    run()
