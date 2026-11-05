"""Inventory original quarterly windows and disclosure clocks, without returns."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from ..broad_cash_combinations_20261105_v1.register import read, save, sha
from ..reported_shares_inputs_20261105_v1.build import filings

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'broad_universe_source_audit_20261105_v1'
PREVIOUS = HERE.parent / 'cash_yield_combinations_20261105_v1'
FIELDS = {
    'parent_income': (['NetIncomeLoss'], 'USD'),
    'revenue': (['Revenues', 'RevenueFromContractWithCustomerExcludingAssessedTax', 'SalesRevenueNet'], 'USD'),
    'basic_EPS': (['EarningsPerShareBasic'], 'USD/shares'),
    'diluted_EPS': (['EarningsPerShareDiluted'], 'USD/shares'),
    'weighted_average_basic_shares': (['WeightedAverageNumberOfSharesOutstandingBasic'], 'shares')}
FORMS = {'10-K', '10-K/A', '10-Q', '10-Q/A', '20-F', '20-F/A', '40-F', '40-F/A'}


def available(row):
    timestamp = datetime.fromisoformat(row['acceptanceDateTime'].replace('Z', '+00:00'))
    assert timestamp.tzinfo is not None
    return timestamp + timedelta(hours=1)


def register():
    previous = read(PREVIOUS / 'protocol.json')
    sources = [PREVIOUS / p for p in ['protocol.json', 'formation/decisions.json', 'screen_completion.json']]
    sources += [HERE / 'references/receipts.json']
    save(HERE / 'readiness_plan_v2.json', {
        'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'Quarterly disclosure readiness only; no new factor formulas, selections or return labels.',
        'history_seen': 'All23prior combination results have been seen; this is adaptive research.',
        'issuer_members': previous['issuer_members'], 'issuer_sectors': previous['issuer_sectors'],
        'unlinked_labels_retained': previous['unlinked_labels_retained'], 'denominator_issuers': 500,
        'fields': FIELDS, 'forms': sorted(FORMS), 'quarter_inclusive_days': [75, 105],
        'same_quarter_year_ago_start_and_end_days': [350, 380], 'maximum_duration_difference_days': 7,
        'selection': 'Latest reportDate then acceptance+1h then accession; amendments included. Same selected accession, exact report-end current quarter and same-quarter prior-year comparator. Missing/conflicting latest report stays unknown. No YTD or annual-as-quarter substitution.',
        'freshness': 'Report period-end age<=183days at decision.',
        'revenue_aliases': 'Different values across standard revenue tags are unknown; no component summation or arbitrary tag preference.',
        'comparison_note': 'This strict latest-report inventory is a diagnostic, not a frozen strategy or a claim that annual filings erase previously known quarterly information.',
        'Q4': 'Only directly reported75-105day windows counted; no annual-minus-nine-month synthesis in this inventory.',
        'EPS': 'Basic/diluted GAAP EPS are not Compustat epspxq. Cross-filing split consistency and eight-quarter surprise histories not admitted.',
        'analyst_surprise': 'EarningsStreak needs dated IBES actual/consensus, absent from this SEC inventory. Do not substitute realized growth for analyst expectations.',
        'sources': {str(p): sha(p) for p in sources}, 'code_sha256': sha(__file__),
        'new_strategy_candidates': 0, 'new_factor_values_computed': False,
        'account_returns_calculated': False, 'orders_enabled': False})


def quarter_choices(rows, end=None):
    result = defaultdict(list)
    for row in rows:
        if not row.get('start') or (end is not None and row['end'] != end):
            continue
        duration = (datetime.fromisoformat(row['end']) - datetime.fromisoformat(row['start'])).days + 1
        if not 75 <= duration <= 105:
            continue
        value = Decimal(str(row['val']))
        if value.is_finite():
            result[(row['start'], row['end'], str(value))].append(row)
    return result


def pair(rows, end):
    current = quarter_choices(rows, end)
    if len(current) != 1:
        return {'status': 'UNKNOWN', 'reason': 'missing_current_quarter' if not current else 'conflicting_current_quarter', 'current_choices': len(current)}
    (start, end, value), evidence = next(iter(current.items()))
    prior = {}
    for key, source in quarter_choices(rows).items():
        s, e, v = key
        start_gap = (datetime.fromisoformat(start) - datetime.fromisoformat(s)).days
        end_gap = (datetime.fromisoformat(end) - datetime.fromisoformat(e)).days
        if 350 <= start_gap <= 380 and 350 <= end_gap <= 380 and abs(start_gap - end_gap) <= 7:
            prior[key] = source
    current_record = {'start': start, 'end': end, 'value': value, 'source_rows': evidence}
    if len(prior) != 1:
        return {'status': 'CURRENT_ONLY', 'reason': 'missing_prior_quarter' if not prior else 'conflicting_prior_quarter', 'current': current_record, 'prior_choices': len(prior)}
    (s, e, v), source = next(iter(prior.items()))
    return {'status': 'SAME_FILING_QUARTER_PAIR_AVAILABLE', 'current': current_record,
            'prior': {'start': s, 'end': e, 'value': v, 'source_rows': source}}


def run():
    plan = read(HERE / 'readiness_plan_v2.json')
    assert sha(__file__) == plan['code_sha256']
    assert all(sha(p) == h for p, h in plan['sources'].items())
    for record in read(HERE / 'references/receipts.json')['sources']:
        assert sha(record['file']) == record['sha256']
    decisions = read(PREVIOUS / 'formation/decisions.json')
    dates = {day: datetime.fromisoformat(record['asof']) for day, record in decisions.items()}
    out = HERE / 'readiness_issuers_v2'; out.mkdir(exist_ok=False)
    counts = Counter(); per_date = {day: Counter() for day in dates}; reasons = Counter()
    sector_counts = defaultdict(Counter); forms = Counter(); sources = {}; selected_filings = set()
    for cik, symbols in plan['issuer_members'].items():
        folder = SOURCE / 'sec_raw' / cik
        metadata = [row for row in filings(folder, sources) if row['form'] in FORMS and row.get('reportDate')]
        for row in metadata:
            row['available_at'] = available(row).isoformat()
        fact_path = folder / 'companyfacts.json'
        receipt = read(fact_path.with_name(fact_path.name + '.receipt.json'))
        assert receipt['status'] == 'CAPTURED' and sha(fact_path) == receipt['sha256']
        sources[str(fact_path)] = receipt['sha256']
        gaap = read(fact_path).get('facts', {}).get('us-gaap', {})
        indexed = defaultdict(list)
        for field, (tags, unit) in FIELDS.items():
            for tag in tags:
                for row in gaap.get(tag, {}).get('units', {}).get(unit, []):
                    indexed[field, row.get('accn')].append({'tag': tag, 'unit': unit, **row})
        assets = defaultdict(list)
        for row in gaap.get('Assets', {}).get('units', {}).get('USD', []):
            if not row.get('start'):
                assets[row.get('accn'), row.get('end')].append(row)
        states, cache = {}, {}
        for day, asof in dates.items():
            possible = [r for r in metadata if datetime.fromisoformat(r['available_at']) <= asof and r['reportDate'] <= day]
            selected = max(possible, key=lambda r: (r['reportDate'], r['available_at'], r['accessionNumber'])) if possible else None
            if selected is None:
                states[day] = {'status': 'UNKNOWN', 'reason': 'no_available_report'}; reasons['no_available_report'] += 1
                continue
            acc, end = selected['accessionNumber'], selected['reportDate']
            selected_filings.add((cik, acc)); forms[selected['form']] += 1
            if acc not in cache:
                pairs = {field: pair(indexed[field, acc], end) for field in FIELDS}
                if gaap.get('NetIncomeLoss', {}).get('label') != 'Net Income (Loss) Attributable to Parent':
                    pairs['parent_income'] = {'status': 'UNKNOWN', 'reason': 'unverified_income_label'}
                values = {Decimal(str(r['val'])) for r in assets[acc, end] if Decimal(str(r['val'])).is_finite()}
                positive_assets = len(values) == 1 and next(iter(values)) > 0
                cache[acc] = {'filing': selected, 'fields': pairs,
                    'assets_positive_and_unique': positive_assets,
                    'assets': {'value': str(next(iter(values))) if positive_assets else None, 'source_rows': assets[acc, end]}}
            stale = (asof.date() - datetime.fromisoformat(end).date()).days > 183
            excluded = decisions[day]['issuer_states'][cik]['eligibility_exclusion']
            states[day] = {'accession': acc, 'stale_period_end': stale, 'lifecycle_exclusion': excluded,
                           'status': 'DISCLOSURE_READINESS_ONLY'}
            for field, row in cache[acc]['fields'].items():
                ok = row['status'] == 'SAME_FILING_QUARTER_PAIR_AVAILABLE' and not stale and not excluded
                current_ok = row['status'] in ['SAME_FILING_QUARTER_PAIR_AVAILABLE', 'CURRENT_ONLY'] and not stale and not excluded
                counts[field + '_current'] += current_ok
                counts[field + '_pair'] += ok
                per_date[day][field + '_pair'] += ok
                sector_counts[plan['issuer_sectors'][cik]][field + '_pair'] += ok
                scaled = ok and cache[acc]['assets_positive_and_unique']
                counts[field + '_pair_positive_assets'] += scaled
                per_date[day][field + '_pair_positive_assets'] += scaled
                if not ok:
                    reasons[field + ':' + (excluded or ('stale_period_end' if stale else row.get('reason', 'unknown')))] += 1
        save(out / (cik + '.json'), {'cik': cik, 'symbols': symbols, 'states': states, 'filings': cache,
            'original_quarterly_filings_authenticated': False, 'quarter_factors_or_returns_computed': False})
        if len(list(out.glob('*.json'))) % 100 == 0:
            print({'issuers_processed': len(list(out.glob('*.json')))}, flush=True)
    result = {'status': 'QUARTERLY_DISCLOSURE_READINESS_INVENTORY_ONLY',
        'completed_at_utc': datetime.now(timezone.utc).isoformat(), 'counts': dict(counts),
        'per_date': {day: dict(c) for day, c in per_date.items()},
        'by_sector': {sector: dict(c) for sector, c in sector_counts.items()},
        'unknown_reasons': dict(reasons), 'selected_report_forms': dict(forms),
        'distinct_selected_filings': len(selected_filings), 'source_files_checked': len(sources),
        'issuer_decision_denominator': 500 * len(dates), 'linked_issuer_decisions': 498 * len(dates),
        'unlinked_issuer_decisions': 2 * len(dates),
        'sources': sources, 'plan_sha256': sha(HERE / 'readiness_plan_v2.json'),
        'new_strategy_candidates': 0, 'new_factor_values_computed': False,
        'quarter_data_admitted_for_trading': False, 'orders_enabled': False}
    save(HERE / 'readiness_summary_v2.json', result)
    print({k: result[k] for k in ['counts', 'selected_report_forms', 'distinct_selected_filings', 'source_files_checked', 'issuer_decision_denominator']})


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['register']:
        register()
    elif sys.argv[1:] == ['run']:
        run()
    else:
        raise SystemExit('Use register, then run.')
