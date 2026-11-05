"""Download public Azure price-file candidates; preserve unresolved identity/basis.

This is a source acquisition and coverage audit, not an account-data adapter.
No remote code is executed. Raw observations stay in the Git-ignored data tree.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import urllib.parse

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import requests

from research.high_quality_factors.sp500_admission_preflight import (
    DATA, EXPECTED, month_end_positions, verify_inputs,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
CACHE = ROOT / 'data/public_backfill_20261104/price_sources'
BASE = 'https://finstorage6ef5xpkr7mo3s.blob.core.windows.net/finance/'
DISCOVERY_COMMIT = 'abe3776d3cdd3b6a193069726d843245e1afa88a'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def original_gaps():
    verify_inputs(DATA)
    if xcals.__version__ != '4.13.2':
        raise ValueError('Expected exchange_calendars==4.13.2')
    sessions = pd.DatetimeIndex(xcals.get_calendar(
        'XNYS', start='2004-01-01', end='2026-01-05').schedule.index)
    intervals = pd.read_parquet(DATA / 'membership_intervals.parquet')
    frames = []
    for i in month_end_positions(sessions, 2005, 2025):
        signal, nxt = sessions[i], sessions[i+1]
        active = intervals.loc[(intervals.start <= signal) &
            (intervals.end.isna() | (signal < intervals.end)), ['ticker']].copy()
        if active.empty or active.ticker.isna().any() or active.ticker.duplicated().any():
            raise ValueError('Invalid source membership')
        active['signal'], active['date'] = signal, nxt
        frames.append(active)
    panel = pd.concat(frames, ignore_index=True)
    dates = sorted(set(panel.date.dt.to_pydatetime()))
    prices = ds.dataset(DATA / 'prices.parquet').to_table(
        columns=['ticker', 'date', 'open'], filter=ds.field('date').isin(dates)).to_pandas()
    if prices.duplicated(['date', 'ticker']).any():
        raise ValueError('Duplicate source prices')
    panel = panel.merge(prices, on=['date', 'ticker'], how='left', validate='many_to_one')
    valid = np.isfinite(panel.open) & panel.open.gt(0)
    gaps = panel.loc[~valid, ['signal', 'date', 'ticker']].sort_values(['date','ticker'])
    if len(gaps) != 5383:
        raise ValueError(f'Frozen source gap count drift: {len(gaps)}')
    verify_inputs(DATA)
    return [{'signal': str(v.signal.date()), 'date': str(v.date.date()),
             'target_label': v.ticker} for v in gaps.itertuples()]


def candidates(label, listing):
    # Suffix stripping is an explicit discovery heuristic, never an identity join.
    bare = re.sub(r'-[0-9]{6}$', '', label)
    possibilities = [bare, bare + '-DELISTED']
    return [v for v in listing if Path(v['name']).name.removesuffix('_30min.txt') in possibilities]


def fetch(meta):
    name = Path(meta['name']).name
    path = CACHE / '30min' / name
    path.parent.mkdir(exist_ok=True, parents=True)
    side = path.with_suffix(path.suffix + '.download.json')
    if path.exists() and side.exists():
        old = json.loads(side.read_text())
        if path.stat().st_size == meta['bytes'] and sha(path) == old['sha256'] and old['listing_etag'] == meta['etag']:
            return old
        raise ValueError(f'Existing bytes differ: {name}')
    url = BASE + urllib.parse.quote(meta['name'], safe='/')
    tmp = path.with_suffix(path.suffix + '.part')
    for attempt in range(3):
        try:
            with requests.get(url, stream=True, timeout=(15, 60), headers={'If-Match': meta['etag']}) as r:
                r.raise_for_status()
                if r.headers.get('ETag') != meta['etag']:
                    raise ValueError('Blob changed since listing')
                h = hashlib.sha256()
                with tmp.open('wb') as f:
                    for block in r.iter_content(1024 * 1024):
                        f.write(block); h.update(block)
                if tmp.stat().st_size != meta['bytes']:
                    raise ValueError('Incomplete download')
                rec = {'file': str(path.relative_to(ROOT)), 'url': url,
                    'bytes': tmp.stat().st_size, 'sha256': h.hexdigest(),
                    'listing_etag': meta['etag'], 'source_last_modified': meta['last_modified'],
                    'retrieved_utc': datetime.now(timezone.utc).isoformat(),
                    'http_status': r.status_code, 'blob_name': meta['name']}
            tmp.replace(path)
            side.write_text(json.dumps(rec, indent=2) + '\n')
            return rec
        except (requests.RequestException, OSError):
            if attempt == 2:
                raise


def audit_file(rec):
    path = ROOT / rec['file']
    if sha(path) != rec['sha256']:
        raise ValueError('Downloaded bytes changed')
    frame = pd.read_csv(path, names=['timestamp','open','high','low','close','volume'], header=None)
    ts = pd.to_datetime(frame.timestamp, errors='raise')
    if frame.shape[1] != 6 or len(frame) == 0:
        raise ValueError('Unexpected schema or empty data')
    op = pd.to_numeric(frame.open, errors='coerce')
    sel = frame.loc[ts.dt.strftime('%H:%M:%S').eq('09:30:00')].copy()
    sel['date'] = ts.loc[sel.index].dt.strftime('%Y-%m-%d')
    bydate = {}
    for day, rows in sel.groupby('date'):
        vals = pd.to_numeric(rows.open, errors='coerce')
        bydate[day] = ('duplicate_0930' if len(rows) != 1 else
                      'positive_0930_adjusted_open' if np.isfinite(vals.iloc[0]) and vals.iloc[0] > 0
                      else 'invalid_0930_open')
    stats = {'blob_name':rec['blob_name'], 'rows':len(frame),
        'start':str(ts.min()), 'end':str(ts.max()),
        'duplicate_timestamps':int(ts.duplicated(keep=False).sum()),
        'invalid_open_rows':int((~np.isfinite(op) | op.le(0)).sum()),
        'rows_0930':len(sel), 'sha256':rec['sha256']}
    if sha(path) != rec['sha256']:
        raise ValueError('Bytes changed during audit')
    return bydate, stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    listing_path = CACHE / 'FirstRate30min_listing.json'
    listing = json.loads(listing_path.read_text())
    gaps = original_gaps()
    all_labels = sorted({v['target_label'] for v in gaps})
    mapping = {label: candidates(label, listing) for label in all_labels}
    required = {v['name']:v for m in mapping.values() for v in m}
    print(json.dumps({'gap_pairs':len(gaps), 'labels':len(all_labels),
        'candidate_files':len(required), 'download_bytes':sum(v['bytes'] for v in required.values())}), flush=True)
    downloaded = []
    if args.download:
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = {pool.submit(fetch, meta):meta for meta in required.values()}
            for future in as_completed(jobs):
                downloaded.append(future.result())
                if len(downloaded) % 20 == 0:
                    print(f'Downloaded {len(downloaded)}/{len(required)} files', flush=True)
    else:
        for meta in required.values():
            side = CACHE / '30min' / (Path(meta['name']).name + '.download.json')
            downloaded.append(json.loads(side.read_text()))
    data, file_stats = {}, []
    for rec in sorted(downloaded, key=lambda x:x['blob_name']):
        rows, stats = audit_file(rec)
        data[rec['blob_name']] = rows
        file_stats.append(stats)
    records = []
    for gap in gaps:
        matches = [{'blob_name':v['name'], 'category':data[v['name']].get(gap['date'], 'no_0930_bar')}
                   for v in mapping[gap['target_label']]]
        positive = sum(v['category'] == 'positive_0930_adjusted_open' for v in matches)
        category = ('no_candidate_file' if not matches else
                    'multiple_positive_candidate_files' if positive > 1 else
                    'one_positive_candidate_file' if positive == 1 else
                    'candidate_file_without_positive_0930')
        records.append({**gap, 'discovery_base':re.sub(r'-[0-9]{6}$','',gap['target_label']),
            'mapping_status':'UNVERIFIED_LABEL_HEURISTIC', 'category':category, 'matches':matches})
    receipt = {
        'status':'DOWNLOADED_NOT_ADMITTED',
        'discovery_repository':'https://github.com/cheukhin1024/Financial-Data-Project-in-Azure',
        'discovery_commit':DISCOVERY_COMMIT,
        'source_inputs':EXPECTED,
        'script_sha256':sha(Path(__file__)), 'listing_sha256':sha(listing_path),
        'source_readme_sha256':sha(CACHE/'FirstRate_SP500_ReadMe.txt'),
        'counts': {'target_gap_pairs':len(gaps), 'target_labels':len(all_labels),
            'downloaded_files':len(downloaded), 'downloaded_bytes':sum(x['bytes'] for x in downloaded),
            'downloaded_rows':sum(x['rows'] for x in file_stats),
            'categories':dict(Counter(x['category'] for x in records))},
        'years': {str(y):dict(Counter(x['category'] for x in records if x['signal'].startswith(str(y))))
                  for y in range(2005,2026)},
        'files':sorted(downloaded,key=lambda x:x['blob_name']), 'file_profiles':file_stats,
        'records':records,
        'limitations':[
            'Suffix stripping and DELISTED filename selection identify candidate files only, not historical security identity.',
            'Source README says prices are adjusted for splits and dividends; positive 09:30 bar is not an unadjusted executable auction open.',
            'Source timezone is US Eastern; no historic publication vintages, payment availability, or complete corporate actions established.',
            'Public anonymous access is advertised by repository; upstream license and mirror redistribution authority are not independently established.',
            'Raw observations are local and Git-ignored; no factor, return, order or account has consumed them.',
            'These are old snapshot gaps; newer snapshot changes are assessed separately.'
        ]}
    verify_inputs(DATA)
    (OUT/'AZURE_PRICE_BACKFILL_RECEIPT.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
    print(json.dumps(receipt['counts'],indent=2), flush=True)


if __name__ == '__main__':
    main()
