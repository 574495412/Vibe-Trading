"""Supplement frozen conditional ORB cohort using the native quote loader only."""
import os
import sys
from datetime import date, timedelta
import pandas as pd
import exchange_calendars as xcals
from dotenv import dotenv_values
from common import HERE, ROOT, PRIOR, read, save, sha

def main():
    out = HERE / 'runtime/inputs_v1'
    out.mkdir(parents=True, exist_ok=False)
    previous = read(PRIOR / 'minute_acquisition.json')
    sources = [r for r in previous['receipts'] if r['status'] == 'grid_complete']
    protocol = {
        'period': ['2025-10-01', '2026-09-30'],
        'warmup_start': '2025-09-23',
        'new_fetch_end': '2026-08-24',
        'symbols': [r['symbol'] for r in sources],
        'universe_contract': 'Same nine complete-grid pilot names, selected using later low-price data. Conditional fixed cohort; formation lookahead and survival conditioning retained. Not full 495-name or independent OOS.',
        'signal': 'Exact prior minute adaptation bytes; no sign, threshold, weight or cost optimization',
        'signal_sha256': sha(PRIOR / 'orb_signal.py'),
        'prior_acquisition_sha256': sha(PRIOR / 'minute_acquisition.json'),
        'native_loader_sha256': sha(ROOT / 'agent/backtest/loaders/longbridge.py'),
        'native_version': '0.1.18 plus local extensions',
        'source': 'Longbridge historical regular-session, NoAdjust, explicit UTC normalization',
        'source_documentation': 'https://open.longbridge.cn/docs/quote/pull/history-candlestick',
        'admission': 'Require every scheduled session/grid. Missing bars remain missing; no filling, synthetic seconds, quote or queue reconstruction. Fail closed before accounts on any incomplete symbol.',
        'outcomes_seen_for_new_period': 0,
        'production_eligible': False,
        'independent_oos': False,
        'orders_submitted': 0,
    }
    save(HERE / 'protocol.json', protocol)
    for k, v in dotenv_values(ROOT / '.env.longbridge-paper', interpolate=False).items():
        if k in {'LONGBRIDGE_APP_KEY', 'LONGBRIDGE_APP_SECRET', 'LONGBRIDGE_ACCESS_TOKEN'} and v:
            os.environ[k] = v
    os.environ['VIBE_TRADING_DATA_CACHE'] = 'false'
    sys.path.insert(0, str(ROOT / 'agent'))
    from backtest.loaders.longbridge import LongbridgeLoader
    loader = LongbridgeLoader()
    cal = xcals.get_calendar('XNYS', start='2025-09-01', end='2026-11-01')
    expected = pd.DatetimeIndex([])
    for day in cal.sessions_in_range('2025-09-23', '2026-09-30'):
        expected = expected.append(pd.date_range(cal.session_open(day), cal.session_close(day), freq='min', inclusive='left').tz_localize(None))
    receipts = []
    for previous_row in sources:
        symbol = previous_row['symbol']
        assert sha(previous_row['path']) == previous_row['sha256']
        parts = [pd.read_csv(previous_row['path'], index_col=0, parse_dates=True)]
        errors = []
        cursor = date(2025, 9, 23)
        n = 0
        while cursor <= date(2026, 8, 24):
            end = min(cursor + timedelta(days=13), date(2026, 8, 24))
            try:
                frame = loader.fetch([symbol], str(cursor), str(end), interval='1m').get(symbol)
                if frame is not None and not frame.empty:
                    part = out / 'chunks' / (symbol + '_' + str(cursor) + '.csv')
                    part.parent.mkdir(parents=True, exist_ok=True)
                    frame.to_csv(part, index_label='date')
                    parts.append(frame)
                else:
                    errors.append({'start': str(cursor), 'end': str(end), 'error': 'empty'})
            except Exception as exc:
                errors.append({'start': str(cursor), 'end': str(end), 'error_type': type(exc).__name__})
            cursor = end + timedelta(days=1)
            n += 1
            print('FETCH', symbol, n, 'through', str(end), 'errors', len(errors), flush=True)
        frame = pd.concat(parts).sort_index()
        assert frame.index.is_unique
        path = out / (symbol + '.csv')
        frame.to_csv(path, index_label='date')
        missing = expected.difference(frame.index)
        extra = frame.index.difference(expected)
        receipts.append({'symbol': symbol, 'path': str(path), 'sha256': sha(path), 'rows': len(frame), 'expected_rows': len(expected), 'missing_minutes': len(missing), 'extra_minutes': len(extra), 'errors': errors, 'status': 'grid_complete' if not len(missing) and not len(extra) and not errors else 'incomplete', 'missing_by_session': {str(d.date()): int(n) for d, n in pd.Series(missing.normalize()).value_counts().items()}})
        save(HERE / 'acquisition.json', {'protocol_sha256': sha(HERE / 'protocol.json'), 'receipts': receipts, 'all_inputs_admitted': len(receipts) == len(sources) and all(r['status'] == 'grid_complete' for r in receipts)})
        print('SYMBOL', symbol, len(frame), receipts[-1]['status'], flush=True)

if __name__ == '__main__':
    main()
