"""Compare two local factor formulas on one static, unadmitted price snapshot.

This post-hoc arithmetic diagnostic never establishes historical membership,
point-in-time availability, investment returns or factor quality. It uses the
same retrospective adjusted-price matrix for both formulas, without a universe
membership mask; the Aethereal file contains current constituents only.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import exchange_calendars as xc
import numpy as np
import pandas as pd
import pyarrow
import pyarrow.dataset as ds

from research.high_quality_factors.momentum import momentum_252_21
from src.factors.zoo.academic.carhart_mom import compute as original_compute


BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
SOURCE = BASE / 'data/aethereal_20261103/sp500-stock-prices.parquet'
SOURCE_SHA256 = '07eedb3d00d061e33293d95ffd8e21667b5ed418520618f29f236314b202fe43'
FILES = {
    'diagnostic': Path(__file__).resolve(),
    'original_factor': ROOT / 'agent/src/factors/zoo/academic/carhart_mom.py',
    'original_helpers': ROOT / 'agent/src/factors/base.py',
    'research_factor': BASE / 'momentum.py',
    'research_price_types': BASE / 'price_types.py',
}
DATES = ('2022-12-30', '2023-12-29', '2024-12-31', '2025-12-31')


def _sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def run_diagnostic():
    """Return aggregate arithmetic differences; never a trading result."""
    before = {name: _sha256(path) for name, path in FILES.items()}
    if _sha256(SOURCE) != SOURCE_SHA256:
        raise ValueError('source snapshot hash mismatch')
    table = ds.dataset(SOURCE, format='parquet').to_table(
        columns=['date', 'ticker', 'adj_close'],
        filter=(ds.field('date') >= '2020-01-01') & (ds.field('date') <= '2025-12-31'),
    )
    data = table.to_pandas()
    if (data[['date', 'ticker']].isna().any().any()
            or data.duplicated(['date', 'ticker']).any()
            or not all(isinstance(x, str) and x for x in data['ticker'])):
        raise ValueError('missing/duplicate date-ticker or invalid label')
    data['date'] = pd.to_datetime(data['date'], format='%Y-%m-%d', errors='raise')
    sessions = xc.get_calendar('XNYS').sessions_in_range('2020-01-01', '2025-12-31')
    calendar = sessions.tz_localize(None) if sessions.tz is not None else sessions
    non_session_rows = int((~data['date'].isin(calendar)).sum())
    close = data.pivot(index='date', columns='ticker', values='adj_close').reindex(calendar)
    original = original_compute({'close': close})
    proxy = momentum_252_21(close)
    rows = []
    for date in DATES:
        old, new = original.loc[date], proxy.loc[date]
        both = old.notna() & new.notna()
        delta = (old[both] - new[both]).abs()
        rows.append({'date': date, 'original_valid': int(old.notna().sum()),
                     'proxy_valid': int(new.notna().sum()), 'both_valid': int(both.sum()),
                     'original_only': int((old.notna() & new.isna()).sum()),
                     'proxy_only': int((old.isna() & new.notna()).sum()),
                     'max_absolute_score_difference': float(delta.max()) if len(delta) else None})
    if _sha256(SOURCE) != SOURCE_SHA256 or before != {name: _sha256(path) for name, path in FILES.items()}:
        raise RuntimeError('source or code changed during diagnostic')
    return {
        'status': 'POST_HOC_ARITHMETIC_ONLY_NOT_ADMITTED',
        'input_sha256': SOURCE_SHA256, 'code_sha256': before,
        'python': sys.version.split()[0], 'numpy': np.__version__, 'pandas': pd.__version__,
        'pyarrow': pyarrow.__version__, 'exchange_calendars': xc.__version__,
        'source_rows_2020_2025': len(data), 'rows_outside_xnys_sessions': non_session_rows,
        'sessions': len(calendar), 'ticker_labels': len(close.columns), 'dates': rows,
        'limitations': [
            'Retrospective current-constituent snapshot; no historical membership mask or price-vintage proof.',
            'No security identity, execution, return, factor quality, or source admission is established.',
            'Direct formula calls bypass Registry; registry loading has separate synthetic tests.',
            'Four selected dates do not establish equivalence in other data or periods.',
        ],
    }


if __name__ == '__main__':
    print(json.dumps(run_diagnostic(), indent=2, sort_keys=True, allow_nan=False))
