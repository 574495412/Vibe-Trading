"""Exact-label availability only; never supplies prices or promotes admission."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
import math
from numbers import Real
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
UPSTREAM = HERE / 'HF_2005_LABEL_DIAGNOSTIC_INITIAL_RECEIPT.json'
PROTOCOL = HERE / 'FINSABER_2005_GAP_PROTOCOL.md'
DATA = HERE / 'data' / 'finsaber_v2_68bb21'
PROTOCOL_HASH = '560744ded352000ad952c0ab0952056d9cc72070e70608b637ffabd3904d275a'
UPSTREAM_HASH = '5b52b894afb2d30f05ccbaba06cb238972cafd85c5f4814dc2c13c2fe3e8d9ad'
SOURCES = {
    2005: (5183145, 'efd23ae6f1aa580a31dc7630ac19abb57bb46d0bbfaadc1b219bd11a95dbcddf'),
    2006: (5200710, '477777e2b7e3cbfbfe2c18bb6bdbdf1e66e661fe82dd5a003ace49bcfcc756c7'),
}
REVISION = '68bb21ef1500591c6f81e0cb934bcf079e807e38'
CATEGORIES = ('no_row', 'multiple_rows', 'unique_positive_open', 'unique_invalid_open')


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def verified_file(path: Path, expected_hash: str, expected_size: int | None = None) -> None:
    if expected_size is not None and path.stat().st_size != expected_size:
        raise ValueError(f'Unexpected file size: {path}')
    if sha256(path) != expected_hash:
        raise ValueError(f'Unexpected SHA-256: {path}')


def classify(gaps: list[dict], bars: pd.DataFrame) -> tuple[list[dict], dict]:
    """Count exact text/date matches; return no vendor CIK or price values."""
    if not {'date', 'symbol', 'open'} <= set(bars.columns):
        raise ValueError('missing source columns')
    matches: dict[tuple[str, str], list] = defaultdict(list)
    for d, symbol, value in bars[['date', 'symbol', 'open']].itertuples(index=False, name=None):
        if not isinstance(symbol, str) or not symbol:
            raise ValueError('invalid symbol')
        # Real source dates are date values. Strict conversion also rejects NaT.
        if isinstance(d, date):
            d = d.isoformat()
        if not isinstance(d, str) or date.fromisoformat(d).isoformat() != d:
            raise ValueError('invalid date')
        matches[(d, symbol)].append(value)
    output = []
    seen = set()
    monthly = defaultdict(Counter)
    for gap in gaps:
        signal, session, ticker = (gap[k] for k in ('signal_date', 'next_session', 'ticker'))
        if date.fromisoformat(signal).isoformat() != signal or date.fromisoformat(session).isoformat() != session:
            raise ValueError('invalid gap date')
        if not isinstance(ticker, str) or not ticker:
            raise ValueError('invalid gap ticker')
        key = (signal, session, ticker)
        if key in seen:
            raise ValueError('duplicate gap key')
        seen.add(key)
        rows = matches.get((session, ticker), [])
        if not rows:
            category = 'no_row'
        elif len(rows) > 1:
            category = 'multiple_rows'
        else:
            try:
                raw = rows[0]
                positive = isinstance(raw, Real) and not isinstance(raw, bool) and math.isfinite(raw) and raw > 0
            except (ValueError, TypeError):
                positive = False
            category = 'unique_positive_open' if positive else 'unique_invalid_open'
        monthly[(signal, session)][category] += 1
        output.append({'signal_date': signal, 'next_session': session, 'ticker': ticker,
                       'daily_category': gap['daily_category'], 'category': category})
    output.sort(key=lambda x: (x['signal_date'], x['next_session'], x['ticker']))
    summary = {'total': {k: sum(c[k] for c in monthly.values()) for k in CATEGORIES},
               'months': [{'signal_date': s, 'next_session': n,
                           **{k: c[k] for k in CATEGORIES}}
                          for (s, n), c in sorted(monthly.items())]}
    return output, summary


def run() -> dict:
    verified_file(PROTOCOL, PROTOCOL_HASH)
    verified_file(UPSTREAM, UPSTREAM_HASH)
    source_paths = {year: DATA / f'price_{year}.parquet' for year in SOURCES}
    for year, (size, digest) in SOURCES.items():
        verified_file(source_paths[year], digest, size)
    with UPSTREAM.open() as f:
        upstream = json.load(f)
    gaps = upstream['pairs']
    if len(gaps) != 1579:
        raise ValueError('unexpected gap count')
    bars = pd.concat([pd.read_parquet(source_paths[y], columns=['date', 'symbol', 'open'])
                      for y in sorted(source_paths)], ignore_index=True)
    pairs, summary = classify(gaps, bars)
    return {
        'status': 'NOT_ADMITTED', 'source_revision': REVISION,
        'protocol_sha256': sha256(PROTOCOL), 'script_sha256': sha256(Path(__file__)),
        'upstream_sha256': UPSTREAM_HASH,
        'sources': {str(y): {'size': SOURCES[y][0], 'sha256': SOURCES[y][1]} for y in sorted(SOURCES)},
        'counts': summary['total'], 'months': summary['months'], 'pairs': pairs,
        'limitations': ['Exact text does not establish security identity or an executable fill.',
                        'Vendor price basis, historical vintage and underlying rights are unverified.',
                        'Source independence, corporate actions and delisting terms are not established.'],
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument('output', type=Path)
    args = p.parse_args()
    args.output.write_text(json.dumps(run(), indent=2, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
