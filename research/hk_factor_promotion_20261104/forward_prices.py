"""Explicit forward-only source failover; never rewrite historical experiments."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parent
FIELDS = ['open', 'high', 'low', 'close', 'volume']


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def checked_frame(directory, record):
    path = directory / (record['symbol'] + '.csv')
    if sha(path) != record['csv_sha256']:
        raise ValueError('Price CSV differs from source manifest')
    frame = pd.read_csv(path, index_col='date', parse_dates=True)
    if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError('Unordered or duplicate price dates')
    return frame


def valid_prices(frame):
    return (np.isfinite(frame[FIELDS]).all(axis=1)
            & (frame[FIELDS] > 0).all(axis=1)
            & (frame.high >= frame[['open', 'close', 'low']].max(axis=1))
            & (frame.low <= frame[['open', 'close', 'high']].min(axis=1)))


def join_forward(prefix, current, session, *, overlap_sessions=20, tolerance_bps=1):
    """Reconfirm an immutable nominal prefix and append only new completed bars."""
    session = pd.Timestamp(session).normalize()
    prefix = prefix.loc[prefix.index <= session, FIELDS].copy()
    current = current.loc[current.index <= session].copy()
    if prefix.empty or current.empty or session not in current.index:
        raise ValueError('Current source has no bar for the completed session')
    if not valid_prices(current.tail(5)).all():
        raise ValueError('Latest current-source bars are invalid or have zero volume')
    if 'split' not in current or (current['split'].dropna() != 1).any():
        raise ValueError('Unreconstructed split prevents nominal-source failover')
    overlap = prefix.index.intersection(current.index)[-overlap_sessions:]
    if len(overlap) != overlap_sessions:
        raise ValueError('Insufficient source overlap')
    if not valid_prices(prefix.loc[overlap]).all() or not valid_prices(current.loc[overlap]).all():
        raise ValueError('Invalid overlap observations')
    difference = ((current.loc[overlap, FIELDS[:4]] / prefix.loc[overlap, FIELDS[:4]]) - 1).abs() * 10000
    largest = float(difference.max().max())
    if largest > tolerance_bps:
        raise ValueError(f'Nominal price disagreement {largest:.6f} bps exceeds tolerance')
    added = current.loc[current.index > prefix.index[-1], FIELDS]
    if not valid_prices(added).all():
        raise ValueError('Invalid new source bars')
    joined = pd.concat([prefix, added])
    if joined.index[-1] != session:
        raise ValueError('Joined prices do not reach the completed session')
    return joined, {'cached_prefix_through': str(prefix.index[-1].date()),
                    'current_source_reconfirmed_through': str(session.date()),
                    'new_yahoo_rows': len(added), 'overlap_sessions': len(overlap),
                    'maximum_ohlc_difference_bps': largest,
                    'volume_values_are_not_asserted_identical': True}


def capture_fallback(yahoo, cache, output, session):
    if output.exists():
        raise FileExistsError('Never overwrite a source-failover snapshot')
    output.mkdir(parents=True)
    ym = json.loads((yahoo / 'manifest.json').read_text())
    tm = json.loads((cache / 'manifest.json').read_text())
    yr = {r['symbol']: r for r in ym['symbols']}
    tr = {r['symbol']: r for r in tm['symbols']}
    policy = json.loads((ROOT / 'protocol.json').read_text())
    records = []
    for symbol in policy['members'] + [policy['benchmark']]:
        joined, checks = join_forward(checked_frame(cache, tr[symbol]), checked_frame(yahoo, yr[symbol]), session)
        path = output / (symbol + '.csv')
        joined.to_csv(path)
        records.append({'symbol': symbol, 'csv_sha256': sha(path), 'rows': len(joined),
                        'prefix_csv_sha256': tr[symbol]['csv_sha256'],
                        'current_csv_sha256': yr[symbol]['csv_sha256'], **checks})
    manifest = {'schema': 'hk-forward-nominal-failover.v1',
                'generated_at': datetime.now(timezone.utc).isoformat(),
                'end_exclusive': str((pd.Timestamp(session) + pd.Timedelta(days=1)).date()),
                'source': 'Frozen Tencent nominal prefix plus currently captured Yahoo nominal bars',
                'yahoo_manifest_path': str(yahoo / 'manifest.json'),
                'yahoo_manifest_sha256': sha(yahoo / 'manifest.json'),
                'prefix_manifest_path': str(cache / 'manifest.json'),
                'prefix_manifest_sha256': sha(cache / 'manifest.json'),
                'amendment_sha256': sha(ROOT / 'forward_source_amendment_v2.json'),
                'code_sha256': sha(__file__), 'symbols': records, 'orders_enabled': False,
                'historical_source_vintage_certified': False,
                'promotion_status': 'NOT_PROMOTED_RESEARCH_SHADOW'}
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest
