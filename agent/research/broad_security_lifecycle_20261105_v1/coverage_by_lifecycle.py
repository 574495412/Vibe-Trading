"""Separate genuine input gaps from dates after an old security ended.

An event-date boundary is descriptive coverage, not a license to trade on that
date. This report deliberately retains unresolved banks and source identities.
"""
from pathlib import Path
from datetime import datetime, timezone
import math
import exchange_calendars as xcals
from .review_lifecycle import HERE, read, save, sha


def run():
    inventory = read(HERE / 'vendor_inventory.json')
    verification = read(HERE / 'candidate_verification.json')
    if verification['status'] != 'VERIFIED_EXTRACTION_ONLY':
        raise ValueError('Candidate extraction has not passed')
    events = {e['symbol']: e for e in read(HERE / 'lifecycle_events.json')['events']}
    sessions = [d.strftime('%Y-%m-%d') for d in xcals.get_calendar(
        'XNYS', start='2022-12-01', end='2026-10-02').sessions_in_range('2022-12-30', '2026-09-30')]
    result = {}
    for symbol, row in inventory['members'].items():
        event = events[symbol]
        candidate_path = Path(row['candidate_file'])
        if sha(candidate_path) != row['candidate_sha256']:
            raise ValueError('Candidate changed')
        valid = set(sessions) - set(row['missing_or_invalid_window_days'])
        halt = event.get('halt')
        unresolved_event_day = None
        if event['kind'] == 'BANK_RECEIVERSHIP_NOT_SHARE_EXCHANGE':
            # Common-equity survival or value must not be inferred from a bank closure.
            assessed = [d for d in sessions if d < event['effective_date']]
            basis = 'PRE_RECEIVERSHIP_ONLY_EQUITY_LIFECYCLE_UNKNOWN'
        elif halt and not event['after_research_cutoff']:
            assessed = [d for d in sessions if d < halt['date'] or
                (d == halt['date'] and halt['session_phase'] == 'AFTER_CLOSE')]
            basis = 'PRE_REPORTED_HALT_BOUND_' + halt['basis']
        elif event['old_common_terminates'] and not event['after_research_cutoff']:
            assessed = [d for d in sessions if d < event['effective_date']]
            unresolved_event_day = event['effective_date'] if event['effective_date'] in sessions else None
            basis = 'STRICTLY_BEFORE_DATE_ONLY_COMPLETION_INTRADAY_UNRESOLVED'
        else:
            assessed = sessions
            basis = 'FULL_WINDOW_CANDIDATE_ALIAS_IDENTITY_NOT_ADMITTED'
        source_records = read(candidate_path)['rows']
        nontrading = verification['members'][symbol]['publisher_nontrading_rows']
        nontrading_dates = {r['date'] for r in nontrading}
        zero_volume = {r['date'] for r in source_records if r['volume'] == 0}
        missing = sorted(set(assessed) - valid)
        unusable_known = sorted(set(assessed) & (nontrading_dates | zero_volume))
        result[symbol] = {
            'package_label': row['package_label'], 'basis': basis,
            'assessed_first': min(assessed) if assessed else None,
            'assessed_last': max(assessed) if assessed else None,
            'assessed_sessions': len(assessed), 'valid_ohlcv_assessed_sessions': len(set(assessed) & valid),
            'missing_or_invalid_assessed_sessions': missing,
            'known_nontrading_or_zero_volume_in_assessed_sessions': unusable_known,
            'complete_numeric_coverage_in_assessed_interval': not missing,
            'dates_outside_assessed_interval': len(sessions) - len(assessed),
            'date_only_event_session_unresolved': unresolved_event_day,
            'later_successor_prices_and_delivery_required': bool((event.get('consideration') or {}).get('stock')),
            'post_event_rows_present': sum(r['date'] > event['effective_date'] for r in source_records),
            'full_account_price_admission': False,
        }
    save(HERE / 'lifecycle_coverage.json', {
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'members': result,
        'counts': {'targets': len(result),
            'complete_numeric_assessed_intervals': sum(r['complete_numeric_coverage_in_assessed_interval'] for r in result.values()),
            'assessed_sessions': sum(r['assessed_sessions'] for r in result.values()),
            'missing_assessed_sessions': sum(len(r['missing_or_invalid_assessed_sessions']) for r in result.values()),
            'full_account_admitted': 0},
        'scope': 'NUMERIC_COVERAGE_OVER_EVENT_BOUNDED_INTERVALS_NOT_TRADABILITY',
        'no_post_event_price_forward_fill': True, 'unresolved_members_removed': False,
        'inputs': {str(HERE / p): sha(HERE / p) for p in
            ['vendor_inventory.json', 'candidate_verification.json', 'lifecycle_events.json']},
        'code_sha256': sha(__file__), 'orders_enabled': False,
    })
    print({'targets': len(result), 'complete_numeric_intervals': sum(r['complete_numeric_coverage_in_assessed_interval'] for r in result.values()),
        'remaining_gaps': {s: r['missing_or_invalid_assessed_sessions'] for s, r in result.items() if r['missing_or_invalid_assessed_sessions']}})


if __name__ == '__main__':
    run()
