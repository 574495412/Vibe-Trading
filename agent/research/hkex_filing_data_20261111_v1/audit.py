"""Independent raw-metadata reconciliation and native endpoint admission audit."""
from collections import Counter
from datetime import datetime
import hashlib
import html
import importlib.metadata
import json
from pathlib import Path
import re
import sys

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'agent'))
from backtest.loaders.filing_windows import admitted_filing_windows

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def save(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n')


def plain(value):
    return ' '.join(html.unescape(re.sub(r'<[^>]*>', ' ', value)).split())


def main():
    data = read(HERE / 'collection_summary.json')
    rules = read(HERE / 'protocol.json'); admission = read(HERE / 'admission_protocol.json')
    assert data['status'] == 'complete_current_search_metadata'
    assert len(data['windows']) == len(rules['members']) * 9 == 90
    assert sha(HERE / 'protocol.json') == data['protocol_sha256']
    assert sha(data['loader_archive']) == data['loader_sha256']
    out = HERE / 'runtime/admission_v1'; out.mkdir(parents=True, exist_ok=False)
    all_records, counts, hashes, seen = [], {}, {}, set()
    raw_count = pages = 0
    for symbol in rules['members']:
        identity_dir = HERE / 'runtime/collection_v1' / symbol / 'identity'
        prefix = (identity_dir / 'prefix.txt').read_text()
        match = re.fullmatch(r'\s*callback\((.*)\);?\s*', prefix, re.S)
        assert match is not None
        candidates = json.loads(match.group(1))['stockInfo']
        exact = [r for r in candidates if r['code'] == symbol[:4].zfill(5)]
        assert len(exact) == 1 and exact[0] == read(identity_dir / 'identity.json')
        for path in identity_dir.iterdir():
            hashes[str(path)] = sha(path)
    for window in data['windows']:
        assert sha(window['manifest']) == window['manifest_sha256']
        assert sha(window['records_path']) == window['records_sha256']
        manifest = read(window['manifest']); code = window['symbol'][:4].zfill(5)
        assert manifest['status'] == 'complete_current_search_window' and manifest['code'] == code
        assert manifest['identity'] == read(HERE / 'runtime/collection_v1' / window['symbol'] / 'identity/identity.json')
        previous = []; payload = None
        for receipt in manifest['receipts']:
            path = Path(receipt['path']); assert sha(path) == receipt['sha256']
            hashes[str(path)] = receipt['sha256']
            if not path.name.startswith('page_'):
                continue
            pages += 1; payload = read(path)
            rows = json.loads(payload['result']) if isinstance(payload['result'], str) else payload['result']
            rows = rows or []
            assert rows[:len(previous)] == previous
            assert payload['loadedRecord'] == len(rows)
            assert payload['hasNextRow'] == (len(rows) < payload['recordCnt'])
            assert all(int(r['TOTAL_COUNT']) == payload['recordCnt'] for r in rows)
            previous = rows
        assert payload is not None and payload['hasNextRow'] is False
        assert len(previous) == payload['recordCnt'] == window['records']
        normalized = read(window['records_path']); assert len(normalized) == len(previous)
        for raw, row in zip(previous, normalized, strict=True):
            assert raw == row['raw']
            stamp = datetime.strptime(plain(raw['DATE_TIME']), '%d/%m/%Y %H:%M')
            observed = datetime.fromisoformat(row['release_hk'])
            assert observed.replace(tzinfo=None) == stamp and observed.utcoffset().total_seconds() == 8 * 3600
            assert observed == datetime.fromisoformat(row['release_utc'])
            assert window['start'] <= stamp.date().isoformat() <= window['end']
            assert code in plain(raw['STOCK_CODE']).split() and row['stock_code'] == code
            key = (code, row['news_id'], row['language']); assert key not in seen; seen.add(key)
            assert row['historical_revision_clock'] is None and row['historical_vintage_certified'] is False
        raw_count += len(previous)
        all_records.extend(normalized)
        counts.setdefault(window['symbol'], {})[str(window['year'])] = len(previous)
        hashes[window['records_path']] = window['records_sha256']
        hashes[window['manifest']] = window['manifest_sha256']
    assert raw_count == data['records']
    # Read exact feature source bytes, not a newly adjusted market-data download.
    owner = HERE.parent / 'crypto_equity_causal_dividend_features_20261110_v23'
    prepared = read(owner / 'features_prepared.json')
    for path, digest in prepared['input_hashes'].items():
        assert sha(path) == digest, path
        hashes[path] = digest
    source = Path(prepared['features_path'])
    prices = pd.read_csv(source / 'cash_reinvestment_feature.csv', index_col=0, parse_dates=True)
    segments = pd.read_csv(source / 'segments.csv', index_col=0, parse_dates=True)
    for path in [source / 'cash_reinvestment_feature.csv', source / 'segments.csv', owner / 'features_prepared.json']:
        hashes[str(path)] = sha(path)
    schedule = xcals.get_calendar('XHKG', start='2018-01-01', end='2026-09-30').schedule
    missing = schedule.index.difference(prices.index)
    assert set(str(x.date()) for x in missing) == set(admission['calendar_exclusions'])
    assert len(prices.index.difference(schedule.index)) == 0
    # The two removed dates have separate exchange announcements, not merely
    # an absence in our quotes. No general missing-price holiday inference.
    official = []
    for label, url in admission['calendar_exclusions'].items():
        response = requests.get(url, timeout=30); response.raise_for_status()
        path = out / f'closure_{label}.html'; path.write_bytes(response.content)
        assert 'cancelled' in response.text.lower() and 'No Trading Today' in response.text
        official.append({'date': label, 'url': url, 'path': str(path), 'sha256': sha(path)})
    schedule = schedule.drop(missing)
    assert schedule.index.equals(prices.index)
    schedule.to_csv(out / 'schedule.csv')
    decisions = pd.DatetimeIndex(pd.Series(prices.index, index=prices.index).groupby(prices.index.to_period('M')).last())
    decisions = decisions[(decisions >= admission['decision_window'][0]) & (decisions <= admission['decision_window'][1])]
    assert len(decisions) == 69
    decision_clocks = schedule['close'].reindex(decisions) + pd.Timedelta(minutes=15)
    wanted = set(admission['categories'])
    def category(row):
        found = re.findall(r'\[([^]]*)\]', row['classification'])
        labels = {label.strip() for bracket in found for label in bracket.split('/')}
        return bool(wanted & labels)
    selected = [r for r in all_records if category(r)]
    source_records = {(r['stock_code'], r['news_id'], r['language']): r for r in selected}
    admitted = admitted_filing_windows(selected, session_closes=schedule['close'], decision_clocks=decision_clocks)
    save(out / 'all_records.json', all_records)
    save(out / 'earnings_records.json', selected)
    save(out / 'clock_windows.json', admitted)
    clock_ok = 0; price_ok = []; unavailable = []
    for row in admitted['chosen']:
        symbol = row['stock_code'][1:] + '.HK'
        dates = pd.DatetimeIndex(row['sessions'])
        cutoff = pd.Timestamp(row['decision_utc']); known = pd.Timestamp(row['available_at'])
        original = source_records[row['stock_code'], row['news_id'], row['language']]
        assert known == pd.Timestamp(original['release_utc']) + pd.Timedelta(hours=1)
        ended = pd.Timestamp(row['window_close_utc'])
        assert cutoff - pd.Timedelta(days=90) <= known <= ended <= cutoff
        assert ended + pd.Timedelta(minutes=15) <= cutoff
        positions = prices.index.get_indexer(dates)
        assert len(dates) == 4 and np.all(np.diff(positions) == 1)
        assert schedule.at[dates[0], 'close'] >= known
        previous = positions[0] - 1
        assert previous < 0 or schedule.iloc[previous]['close'] < known
        clock_ok += 1
        stock = prices[symbol].reindex(dates); benchmark = prices['2800.HK'].reindex(dates)
        stock_segment = segments[symbol].reindex(dates); bench_segment = segments['2800.HK'].reindex(dates)
        good = (np.isfinite(stock).all() and stock.gt(0).all() and np.isfinite(benchmark).all()
                and benchmark.gt(0).all() and stock_segment.ge(0).all() and stock_segment.nunique() == 1
                and bench_segment.ge(0).all() and bench_segment.nunique() == 1)
        if good:
            price_ok.append({**row, 'symbol': symbol})
        else:
            unavailable.append({**row, 'symbol': symbol, 'reason': 'price_or_action_segment_unknown'})
    # Prefix causality: future announcements and calendar tails cannot change
    # already admitted endpoints. This does not certify provider vintage.
    cutoff = pd.Timestamp('2024-01-01')
    truncated = admitted_filing_windows(selected, session_closes=schedule.loc[schedule.index < cutoff, 'close'],
                                       decision_clocks=decision_clocks.loc[decision_clocks.index < cutoff])
    assert truncated['chosen'] == [r for r in admitted['chosen'] if r['decision'] < '2024-01-01']
    save(out / 'price_admitted_windows.json', price_ok)
    save(out / 'price_unavailable_windows.json', unavailable)
    coverage = Counter(r['decision'] for r in price_ok)
    native = ROOT / 'agent/backtest/loaders/filing_windows.py'
    (out / 'filing_windows.py').write_bytes(native.read_bytes())
    for path in [HERE / 'protocol.json', HERE / 'admission_protocol.json', Path(__file__), native,
                 HERE / 'collection_summary.json', ROOT / 'agent/backtest/loaders/hkex_filings.py']:
        hashes[str(path)] = sha(path)
    for path in out.glob('*'):
        if path.is_file():
            hashes[str(path)] = sha(path)
    summary = {'metadata_status': 'complete_current_search_metadata', 'windows': 90, 'records': raw_count,
               'cumulative_pages_checked': pages, 'per_symbol_year': counts,
               'earnings_classified_records': len(selected), 'calendar_sessions': len(schedule),
               'exchange_calendars_version': importlib.metadata.version('exchange_calendars'),
               'calendar_exclusions': official, 'decision_count': len(decisions), 'clock_checks': clock_ok,
               'price_admitted_decision_windows': len(price_ok), 'price_unknown_windows': len(unavailable),
               'per_stock_admitted': dict(Counter(r['symbol'] for r in price_ok)),
               'monthly_event_coverage': dict(coverage), 'prefix_causality': True,
               'historical_vintage_certified': False, 'historical_identity_lineage_certified': False,
               'historical_revision_clocks_certified': False, 'factor_analysis_run': False,
               'native_hk_event_factor_ready': False, 'account_backtests': 0,
               'files': hashes, 'broader_goal_complete': False}
    save(HERE / 'admission.json', summary)
    print({k: v for k, v in summary.items() if k not in {'files', 'per_symbol_year', 'monthly_event_coverage', 'calendar_exclusions'}}, flush=True)


if __name__ == '__main__':
    main()
