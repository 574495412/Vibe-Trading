"""Coverage-only month admission, declared before viewing new account outcomes."""
import sys
import pandas as pd
import exchange_calendars as xcals
from common import HERE, read, save, sha

def main():
    acquired = read(HERE / 'acquisition.json')
    plan = read(HERE / 'protocol.json')
    assert len(acquired['receipts']) == len(plan['symbols'])
    cal = xcals.get_calendar('XNYS', start='2025-09-01', end='2026-11-01')
    indexes = {}
    for r in acquired['receipts']:
        assert sha(r['path']) == r['sha256']
        indexes[r['symbol']] = pd.read_csv(r['path'], usecols=['date'], parse_dates=['date']).date
    rows = []
    for month in pd.period_range('2025-10', '2026-09', freq='M'):
        days = cal.sessions_in_range(str(month.start_time.date()), str(month.end_time.date()))
        first = cal.sessions.get_loc(days[0])
        warmup = cal.sessions[first - 5]
        expected = pd.DatetimeIndex([])
        for day in cal.sessions_in_range(warmup, days[-1]):
            expected = expected.append(pd.date_range(cal.session_open(day), cal.session_close(day), freq='min', inclusive='left').tz_localize(None))
        missing = {s: len(expected.difference(pd.DatetimeIndex(index))) for s, index in indexes.items()}
        rows.append({'period': str(month), 'start_date': str(warmup.date()), 'evaluation_start_date': str(days[0].date()), 'end_date': str(days[-1].date()), 'sessions': len(days), 'missing_by_symbol': missing, 'admitted': not any(missing.values())})
    save(HERE / 'monthly_admission.json', {
        'policy': 'Separate fresh USD 10000 native accounts for every raw-grid-complete calendar month plus five prior sessions, all same nine names, both unchanged costs. Selection depends only on source grid, never returns. Native OHLC invalid-row removal retains pilot convention and is explicitly counted, not hidden as full completeness.',
        'declared_before_monthly_account_outcomes': True,
        'continuous_year_admitted': acquired['all_inputs_admitted'],
        'continuous_year_status': 'ADMITTED' if acquired['all_inputs_admitted'] else 'NOT_RUN_INCOMPLETE_SOURCE_GRID',
        'months': rows, 'independent_oos': False,
        'no_disjoint_month_concatenation_or_annualization': True,
        'source_acquisition_sha256': sha(HERE / 'acquisition.json')})
    print('ADMISSION', sum(r['admitted'] for r in rows), '/', len(rows), 'months', flush=True)

if __name__ == '__main__':
    main()
