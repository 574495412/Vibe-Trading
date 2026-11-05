"""Independent evidence-integrity and calendar-bound checks.

Does not import the event reviewer or coverage generator. This cannot replace
legal interpretation, original-vintage price validation or broker evidence.
"""
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import hashlib
import json
import exchange_calendars as xcals

HERE = Path(__file__).resolve().parent


def load(p):
    return json.loads(Path(p).read_text())


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run():
    review = load(HERE / 'lifecycle_events.json')
    coverage = load(HERE / 'lifecycle_coverage.json')
    inventory = load(HERE / 'vendor_inventory.json')
    extraction = load(HERE / 'candidate_verification.json')
    originals = load(HERE / 'legal_capture_summary.json')['results']
    counts = Counter()
    errors = []

    def check(condition, label):
        counts['assertions'] += 1
        if not condition:
            errors.append(label)

    for record in originals:
        check(digest(record['file']) == record['sha256'], 'ORIGINAL:' + record['key'])
        counts['original_legal_documents'] += 1
    for doc, code in [(review, 'review_lifecycle.py'), (coverage, 'coverage_by_lifecycle.py')]:
        check(digest(HERE / code) == doc['code_sha256'], 'CODE:' + code)
        for path, expected in doc['inputs'].items():
            check(digest(path) == expected, 'INPUT:' + path)
    events = review['events']
    check(len(events) == len({e['symbol'] for e in events}), 'DUPLICATE_SYMBOL')
    check({e['symbol'] for e in events} == set(inventory['members']) | {'BLK', 'XOM'}, 'TARGETS')
    check(review['target_count'] == len(events), 'TARGET_COUNT')
    for event in events:
        symbol = event['symbol']
        ref = event['source']
        check(digest(ref['file']) == ref['sha256'], 'EVENT_SOURCE:' + symbol)
        for evidence in event['evidence']:
            text = Path(evidence['text_file']).read_text()
            check(digest(evidence['text_file']) == evidence['text_sha256'], 'TEXT_HASH:' + symbol)
            check(text[evidence['start']:evidence['end']] == evidence['needle'], 'PASSAGE:' + symbol)
            counts['bound_passages'] += 1
        if ref['accepted_at']:
            clock = datetime.fromisoformat(ref['accepted_at'].replace('Z', '+00:00'))
            check(clock.tzinfo is not None, 'TIMEZONE:' + symbol)
            check(datetime.fromisoformat(ref['research_available_at_with_one_hour_lag']) - clock == timedelta(hours=1), 'AVAILABILITY_LAG:' + symbol)
        else:
            check(ref['research_available_at_with_one_hour_lag'] is None, 'FABRICATED_AVAILABILITY:' + symbol)
        check(event['after_research_cutoff'] == (event['effective_date'] > review['research_cutoff']), 'CUTOFF:' + symbol)
        check(event['effective_at'] is None and event['cash_available_at'] is None and event['stock_available_at'] is None, 'FABRICATED_CLOCK:' + symbol)
        check(event['execution_admitted'] is False and event['full_lifecycle_verified'] is False, 'PREMATURE_ADMISSION:' + symbol)
        terms = event.get('consideration') or {}
        cash = terms.get('fixed_cash_usd_per_share')
        if cash is not None:
            check(isinstance(cash, str) and Decimal(cash).is_finite() and Decimal(cash) >= 0, 'CASH:' + symbol)
        stock = terms.get('stock')
        if stock:
            check(isinstance(stock['shares_per_old_share'], str) and Decimal(stock['shares_per_old_share']) > 0, 'SHARE_RATIO:' + symbol)
        for right in terms.get('contingent_rights', []):
            check(right['value_usd'] is None and Decimal(right['units_per_old_share']) > 0, 'DROPPED_RIGHT:' + symbol)
        if event['kind'] == 'BANK_RECEIVERSHIP_NOT_SHARE_EXCHANGE':
            check(event['consideration'] is None and event['old_common_recovery_usd'] is None, 'BANK_DEPOSITS_AS_COMMON:' + symbol)
        counts['event_records'] += 1

    calendar = xcals.get_calendar('XNYS', start='2022-12-01', end='2026-10-02')
    session_days = {x.date().isoformat() for x in calendar.sessions_in_range('2022-12-30', review['research_cutoff'])}
    totals = Counter()
    for symbol, record in coverage['members'].items():
        assessed = {x for x in session_days if record['assessed_first'] <= x <= record['assessed_last']}
        check(len(assessed) == record['assessed_sessions'], 'CALENDAR_COUNT:' + symbol)
        candidate = load(inventory['members'][symbol]['candidate_file'])
        valid = set()
        for bar in candidate['rows']:
            if bar['date'] not in assessed:
                continue
            fields = [bar[k] for k in ['open', 'high', 'low', 'close', 'volume']]
            finite = all(v is not None and Decimal(str(v)).is_finite() for v in fields)
            if finite and min(fields[:4]) > 0 and fields[4] >= 0 and bar['low'] <= min(bar['open'], bar['close']) <= max(bar['open'], bar['close']) <= bar['high']:
                valid.add(bar['date'])
        missing = sorted(assessed - valid)
        check(missing == record['missing_or_invalid_assessed_sessions'], 'MISSING_SESSIONS:' + symbol)
        check(len(valid) == record['valid_ohlcv_assessed_sessions'], 'VALID_SESSIONS:' + symbol)
        nontrade = {r['date'] for r in extraction['members'][symbol]['publisher_nontrading_rows']}
        zero = {r['date'] for r in candidate['rows'] if r['volume'] == 0}
        check(sorted(assessed & (nontrade | zero)) == record['known_nontrading_or_zero_volume_in_assessed_sessions'], 'NONTRADING:' + symbol)
        check(record['complete_numeric_coverage_in_assessed_interval'] == (not missing), 'COVERAGE_CLASS:' + symbol)
        totals['assessed_sessions'] += len(assessed)
        totals['missing_assessed_sessions'] += len(missing)
        totals['complete_numeric_assessed_intervals'] += int(not missing)
    for key, value in totals.items():
        check(coverage['counts'][key] == value, 'TOTAL:' + key)
    check({e['symbol'] for e in events if e['after_research_cutoff']} == {'QRVO', 'WBD'}, 'FUTURE_EVENTS')
    check(all(r['full_account_price_admission'] is False for r in coverage['members'].values()), 'FULL_ACCOUNT_ADMISSION')
    for record in load(HERE / 'successor_capture.json')['results']:
        check(digest(record['file']) == record['sha256'] and record['expected_cik'] == record['response_cik'], 'SUCCESSOR:' + record['symbol_lead'])
        counts['successor_documents'] += 1

    output = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'PASS_EVIDENCE_BINDINGS_AND_COVERAGE_ARITHMETIC' if not errors else 'FAIL',
        'counts': dict(counts), 'coverage_totals': dict(totals), 'errors': errors,
        'legal_semantic_review_is_human_not_independently_automated': True,
        'execution_or_broker_validation': False, 'code_sha256': digest(__file__),
        'orders_enabled': False}
    with (HERE / 'review_verification.json').open('x') as f:
        json.dump(output, f, indent=2, sort_keys=True)
        f.write('\n')
    print({k: output[k] for k in ('status', 'counts', 'coverage_totals', 'errors')})
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    run()
