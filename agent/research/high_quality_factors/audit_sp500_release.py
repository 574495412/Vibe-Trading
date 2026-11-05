"""Audit downloaded S&P source coverage and identity, never factor outcomes.

Inputs must be the separately hashed 2026-10-31 release files and the pinned
identity files described in SP500_ROLLING_DATA_RECEIPT_20261031.json. SPY
sessions are only a proxy calendar; matching snapshots verify internal
consistency, not the historical provenance or tradability of membership.
"""

import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.dataset as ds

parser = argparse.ArgumentParser(description=__doc__)
base = Path(__file__).resolve().parent
parser.add_argument('--data-dir', type=Path, default=base / 'data' / 'sp500_20261031')
parser.add_argument('--output', type=Path, help='optional path for the aggregate audit JSON')
args = parser.parse_args()
p = args.data_dir
receipt = json.loads((base / 'SP500_ROLLING_DATA_RECEIPT_20261031.json').read_text())
required = {
    'prices.parquet', 'members.parquet', 'membership_intervals.parquet',
    'recycled_tickers.csv', 'verification_report.txt', 'no_trade_days.csv',
    'exit_gaps.csv', 'crsp_identity.csv', 'README_6738888.md',
    'perma_ids_6738888.csv', 'series_carves_6738888.csv', 'series_end_6738888.csv',
}
assets = receipt['assets']
if len(assets) != len(required) or {a['name'] for a in assets} != required:
    raise SystemExit('receipt does not identify exactly the expected files')
for asset in assets:
    file = p / asset['name']
    if not file.is_file() or file.stat().st_size != asset['bytes']:
        raise SystemExit(f'missing or size mismatch: {asset["name"]}')
    digest = hashlib.sha256()
    with file.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    if digest.hexdigest() != asset['sha256']:
        raise SystemExit(f'hash mismatch: {asset["name"]}')
members = pd.read_parquet(p/'members.parquet')
iv = pd.read_parquet(p/'membership_intervals.parquet')
px = ds.dataset(p/'prices.parquet', format='parquet')
snap_mismatches=[]
for date, group in members.groupby('date', sort=True):
    eligible = iv[(iv.start <= date) & (iv.end.isna() | (date < iv.end))]
    snapshot=set(group.ticker); expanded=set(eligible.ticker)
    if snapshot != expanded or eligible.ticker.duplicated().any():
        snap_mismatches.append({'date':str(date.date()), 'snapshot_only':len(snapshot-expanded), 'interval_only':len(expanded-snapshot), 'interval_duplicates':int(eligible.ticker.duplicated().sum())})

out={
    'snapshot_dates':members.date.nunique(),
    'interval_vs_snapshots_mismatch_dates':len(snap_mismatches),
    'first_10_mismatch_dates':snap_mismatches[:10],
    'null_ends':int(iv.end.isna().sum()),
    'years':{}
}
for year in range(2004, 2026):
    start=pd.Timestamp(f'{year}-01-01'); end=pd.Timestamp(f'{year+1}-01-01')
    table=px.to_table(columns=['date','ticker','open','high','low','close','volume','adj_close','source'],filter=(ds.field('date') >= start.to_pydatetime()) & (ds.field('date') < end.to_pydatetime()))
    q=table.to_pandas()
    dates=sorted(q.loc[q.ticker.eq('SPY'),'date'].unique())
    frames=[]
    for date in dates:
        elig=iv.loc[(iv.start<=date)&(iv.end.isna()|(date<iv.end)),['ticker']].copy()
        elig['date']=date; frames.append(elig)
    m=pd.concat(frames,ignore_index=True)
    joint=m.merge(q,on=['date','ticker'],how='left',validate='one_to_one',indicator=True)
    o=joint[['open','high','low','close']]
    valid_ohlc=np.isfinite(o).all(axis=1)&(o>0).all(axis=1)
    out['years'][str(year)]={
        'reference_calendar':'SPY bar dates; no independent calendar verification', 'sessions':len(dates),
        'expanded_member_rows':len(m), 'members_per_session_min':int(m.groupby('date').size().min()),
        'members_per_session_max':int(m.groupby('date').size().max()),
        'missing_price_rows':int(joint['_merge'].eq('left_only').sum()),
        'nonpositive_or_missing_adjusted_close':int((~np.isfinite(joint.adj_close) | (joint.adj_close<=0)).sum()),
        'nonpositive_or_missing_ohlc':int((~valid_ohlc).sum()),
        'zero_or_missing_volume':int((~np.isfinite(joint.volume) | (joint.volume<=0)).sum()),
        'sources':{str(k):int(v) for k,v in joint['source'].fillna('<missing>').value_counts().items()},
    }

identity=pd.read_csv(p/'crsp_identity.csv')
perma=pd.read_csv(p/'perma_ids_6738888.csv')
carves=pd.read_csv(p/'series_carves_6738888.csv')
ends=pd.read_csv(p/'series_end_6738888.csv')
out['identity']={
    'interval_tickers':int(iv.ticker.nunique()), 'crsp_identity_rows':len(identity),
    'crsp_identity_distinct_labels':int(identity.label.nunique()),
    'crsp_labels_exactly_matching_intervals':int(len(set(identity.label)&set(iv.ticker))),
    'crsp_missing_permno':int(identity.permno.isna().sum()),
    'crsp_rows_with_rivals_gt_zero':int((identity.rivals.fillna(0)>0).sum()),
    'perma_rows':len(perma), 'perma_labels_matching_intervals':int(len(set(perma.label)&set(iv.ticker))),
    'carve_rows':len(carves), 'series_end_rows':len(ends)
}
rendered=json.dumps(out,indent=2)+'\n'
print(rendered, end='')
if args.output:
    args.output.write_text(rendered)
