"""Independent row-by-row reconstruction; does not import inventory.py.

This verifies extraction, not vendor correctness, security identity or tradability.
"""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import csv
import hashlib
import json
import math
import pandas as pd
import pyarrow.parquet as pq
import exchange_calendars as xcals

HERE = Path(__file__).resolve().parent


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def load(path):
    return json.loads(Path(path).read_text())


def run():
    plan = load(HERE / 'vendor_inventory_plan.json')
    summary = load(HERE / 'vendor_inventory.json')
    errors = []
    for path, expected in plan['sources'].items():
        if digest(path) != expected:
            errors.append('SOURCE_CHANGED:' + path)
    if digest(HERE / 'vendor_inventory_plan.json') != summary['plan_sha256']:
        errors.append('PLAN_CHANGED')
    parquet = next(Path(p) for p in plan['sources'] if p.endswith('prices.parquet'))
    source_sha = digest(parquet)
    # A different reader/selection path from the candidate generator.
    original = pq.read_table(parquet, filters=[
        ('ticker', 'in', list(plan['package_labels'].values())),
        ('date', '>=', pd.Timestamp(plan['period'][0])),
        ('date', '<=', pd.Timestamp(plan['period'][1])),
    ]).to_pandas()
    no_trade_path = HERE.parent / 'high_quality_factors/data/public_backfill_20261104/johnbrick/no_trade_days.csv'
    if digest(no_trade_path) != plan['no_trade_days_sha256']:
        errors.append('NO_TRADE_SOURCE_CHANGED')
    with no_trade_path.open() as f:
        no_trade = list(csv.DictReader(f))
    sessions = {d.strftime('%Y-%m-%d') for d in xcals.get_calendar(
        'XNYS', start='2022-12-01', end='2026-10-02').sessions_in_range('2022-12-30', '2026-09-30')}
    counts = Counter()
    results = {}
    if set(plan['target_symbols']) != set(summary['members']):
        errors.append('TARGET_SET_CHANGED')
    for symbol, member in summary['members'].items():
        path = Path(member['candidate_file'])
        candidate = load(path)
        local_errors = []
        if digest(path) != member['candidate_sha256']:
            local_errors.append('CANDIDATE_CHANGED')
        if candidate['source_parquet_sha256'] != source_sha:
            local_errors.append('SOURCE_HASH_MISMATCH')
        label = plan['package_labels'][symbol]
        if candidate['historical_label'] != symbol or candidate['package_label'] != label:
            local_errors.append('LABEL_CHANGED')
        source = original.loc[(original.ticker == label) &
            (original.date >= pd.Timestamp(plan['period'][0])) &
            (original.date <= pd.Timestamp(plan['period'][1]))].sort_values('date')
        expected = []
        for row in source.to_dict('records'):
            expected.append({k: (v.strftime('%Y-%m-%d') if k == 'date' else None if pd.isna(v) else v)
                for k, v in row.items()})
        if candidate['rows'] != expected:
            local_errors.append('ROW_VALUES_OR_ORDER_DIFFER')
        dates = [r['date'] for r in expected]
        valid, invalid, zero = set(), [], []
        for row in expected:
            if row['date'] not in sessions:
                continue
            prices = [row[k] for k in ('open', 'high', 'low', 'close')]
            volume = row['volume']
            good = all(p is not None and math.isfinite(p) and p > 0 for p in prices)
            good = good and volume is not None and math.isfinite(volume) and volume >= 0
            if good:
                good = row['low'] <= min(row['open'], row['close']) and max(row['open'], row['close']) <= row['high']
            if good:
                valid.add(row['date'])
            else:
                invalid.append(row['date'])
            if volume == 0:
                zero.append(row['date'])
        checks = {
            'raw_rows': len(expected), 'first': min(dates) if dates else None,
            'last': max(dates) if dates else None,
            'valid_ohlcv_window_days': len(valid), 'invalid_window_days': invalid,
            'zero_volume_window_days': zero, 'duplicate_dates': len(dates) != len(set(dates)),
            'missing_or_invalid_window_days': sorted(sessions - valid),
            'source_counts': dict(Counter(row['source'] for row in expected)),
        }
        for key, value in checks.items():
            if member[key] != value:
                local_errors.append('SUMMARY_MISMATCH:' + key)
        carries = [r for r in no_trade if r['ticker'] == label and r['date'] in set(dates)]
        results[symbol] = {'package_label': label, 'verified_rows': len(expected),
            'valid_ohlcv_window_days': len(valid), 'publisher_nontrading_rows': carries,
            'zero_volume_window_days': zero, 'errors': local_errors,
            'security_or_execution_admission': False}
        errors.extend(symbol + ':' + e for e in local_errors)
        counts['rows'] += len(expected)
        counts['ohlcv_window_days'] += len(valid)
        counts['publisher_nontrading_rows'] += len(carries)
    result = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'VERIFIED_EXTRACTION_ONLY' if not errors else 'FAIL',
        'target_count': len(results), 'counts': dict(counts), 'members': results,
        'errors': errors, 'vendor_correctness_verified': False,
        'source_parquet_sha256': source_sha, 'code_sha256': digest(__file__),
        'orders_enabled': False}
    with (HERE / 'candidate_verification.json').open('x') as f:
        json.dump(result, f, indent=2, sort_keys=True, allow_nan=False)
        f.write('\n')
    print({k: result[k] for k in ('status', 'target_count', 'counts', 'errors')})
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    run()
