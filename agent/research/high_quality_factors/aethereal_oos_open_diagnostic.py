"""Retrospective exact-label open diagnostics; no factor/account calculation."""
from collections import Counter, defaultdict
from hashlib import sha256
from math import isclose, isfinite
from pathlib import Path
import json

import exchange_calendars as xc
import pandas as pd
import pyarrow.dataset as ds

BASE = Path(__file__).resolve().parent
PATHS = {
    'aethereal': ('data/aethereal_20261103/sp500-stock-prices.parquet', '07eedb3d00d061e33293d95ffd8e21667b5ed418520618f29f236314b202fe43'),
    'johnbrick_prices': ('data/sp500_20261031/prices.parquet', '65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26'),
    'johnbrick_members': ('data/sp500_20261031/membership_intervals.parquet', '1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0'),
}


def digest(path):
    h = sha256()
    with path.open('rb') as stream:
        while chunk := stream.read(4 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _open_status(records):
    if not records:
        return 'no_row', None, None
    if len(records) != 1:
        return 'multiple_rows', None, None
    value, source = records[0]
    if isinstance(value, bool) or value is None or not isfinite(value) or value <= 0:
        return 'invalid_open', None, None
    return 'valid', float(value), source


def _active_members(members, decision):
    active = members[(members.start <= decision) & (members.end.isna() | (members.end > decision))]
    if active.ticker.isna().any() or active.ticker.duplicated().any():
        raise ValueError('ambiguous target membership intervals')
    return active.ticker


def run():
    paths = {name: BASE / spec[0] for name, spec in PATHS.items()}
    if any(digest(paths[name]) != spec[1] for name, spec in PATHS.items()):
        raise ValueError('input hash does not match frozen protocol')
    calendar = xc.get_calendar('XNYS', start='2021-01-01', end='2026-01-15')
    pairs = []
    for year in range(2022, 2026):
        for month in range(1, 13):
            start = pd.Timestamp(year=year, month=month, day=1)
            end = start + pd.offsets.MonthEnd(0)
            decision = calendar.sessions_in_range(start, end)[-1]
            following = calendar.next_session(decision)
            pairs.append((decision, following))
    target_days = {following for _, following in pairs}
    members = pd.read_parquet(paths['johnbrick_members'])
    if not {'ticker', 'start', 'end'} <= set(members.columns):
        raise ValueError('membership schema mismatch')
    aether = pd.read_parquet(paths['aethereal'], columns=['date', 'ticker', 'open'])
    aether['date'] = pd.to_datetime(aether.date, format='%Y-%m-%d', errors='raise')
    aether = aether[aether.date.isin(target_days)]
    dataset = ds.dataset(paths['johnbrick_prices'], format='parquet')
    john = dataset.to_table(columns=['date', 'ticker', 'open', 'source'],
        filter=(ds.field('date') >= pd.Timestamp('2022-01-01')) &
               (ds.field('date') <= pd.Timestamp('2026-01-15'))).to_pandas()
    john = john[john.date.isin(target_days)]
    def index(frame, has_source):
        result = defaultdict(list)
        cols = ['date', 'ticker', 'open'] + (['source'] if has_source else [])
        for row in frame[cols].itertuples(index=False, name=None):
            day, ticker, value = row[:3]
            if not isinstance(ticker, str) or not ticker:
                raise ValueError('invalid ticker label')
            result[(day, ticker)].append((value, row[3] if has_source else None))
        return result
    a_idx, j_idx = index(aether, False), index(john, True)
    statuses, by_source, by_year = Counter(), defaultdict(Counter), defaultdict(Counter)
    total = 0
    for decision, following in pairs:
        for ticker in _active_members(members, decision):
            a_status, a_value, _ = _open_status(a_idx.get((following, ticker), []))
            j_status, j_value, source = _open_status(j_idx.get((following, ticker), []))
            total += 1
            for counter in (statuses, by_year[str(decision.year)]):
                counter['target_pairs'] += 1
                counter['aethereal_' + a_status] += 1
                counter['johnbrick_' + j_status] += 1
            if a_status == j_status == 'valid':
                match = isclose(a_value, j_value, rel_tol=1e-6, abs_tol=0.01)
                field = 'both_valid_within_tolerance' if match else 'both_valid_outside_tolerance'
                statuses[field] += 1
                by_year[str(decision.year)][field] += 1
                by_source[str(source) if source is not None else '<missing>'][field] += 1
    if any(digest(paths[name]) != spec[1] for name, spec in PATHS.items()):
        raise RuntimeError('input changed during diagnostic')
    return {'status': 'NOT_ADMITTED', 'input_sha256': {n: s[1] for n, s in PATHS.items()},
            'decision_months': len(pairs), 'target_pairs': total, 'counts': dict(statuses),
            'by_decision_year': {k: dict(v) for k, v in sorted(by_year.items())},
            'both_valid_by_johnbrick_source': {k: dict(v) for k, v in sorted(by_source.items())},
            'comparison': 'exact ticker string and date only; math.isclose(rel_tol=1e-6, abs_tol=0.01)',
            'limitations': 'Retrospective index subset and current survivors; no PIT identity, independent provenance, execution or economic admission.'}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, sort_keys=True))
