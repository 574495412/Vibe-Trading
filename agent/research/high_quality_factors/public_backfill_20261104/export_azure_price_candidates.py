"""Export usable local candidate rows without promoting them to admitted prices."""
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
DATA = ROOT / 'data/public_backfill_20261104/price_sources'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def main():
    receipt_path = OUT / 'AZURE_PRICE_BACKFILL_RECEIPT.json'
    receipt_hash = sha(receipt_path)
    rec = json.loads(receipt_path.read_text())
    frames = []
    lookup = {}
    for f in rec['files']:
        path = ROOT / f['file']
        if sha(path) != f['sha256']:
            raise ValueError(f'Changed input: {path}')
        table = pd.read_csv(path, header=None)
        if table.shape[1] != 6:
            raise ValueError('Expected exactly six source columns')
        table.columns = ['source_timestamp','open','high','low','close','volume']
        ts = pd.to_datetime(table.source_timestamp, errors='raise')
        table = table.loc[ts.dt.strftime('%H:%M:%S').eq('09:30:00')].copy()
        table['session'] = ts.loc[table.index].dt.strftime('%Y-%m-%d')
        table['open'] = pd.to_numeric(table.open, errors='raise')
        # Reject duplicated timestamps as a usable candidate rather than choose one.
        table = table.loc[~table.source_timestamp.duplicated(keep=False) &
                          np.isfinite(table.open) & table.open.gt(0)]
        lookup[f['blob_name']] = (table, f)
        if sha(path) != f['sha256']:
            raise ValueError('Input changed during export')
    for gap in rec['records']:
        for match in gap['matches']:
            if match['category'] != 'positive_0930_adjusted_open':
                continue
            table, f = lookup[match['blob_name']]
            row = table.loc[table.session.eq(gap['date'])].copy()
            if len(row) != 1:
                raise ValueError('Receipt and independently parsed rows disagree')
            row['target_label'] = gap['target_label']
            row['signal_date'] = gap['signal']
            row['source_label'] = Path(f['blob_name']).name.removesuffix('_30min.txt')
            row['source_blob'] = f['blob_name']
            row['source_url'] = f['url']
            row['source_sha256'] = f['sha256']
            row['price_basis'] = 'publisher_split_and_dividend_adjusted'
            row['identity_status'] = 'UNVERIFIED_LABEL_HEURISTIC'
            row['timestamp_timezone'] = 'US_Eastern_per_publisher'
            row['bar_timestamp_convention'] = 'START_PER_CURRENT_VENDOR_FAQ_MIRROR_UNVERIFIED'
            row['bar_timestamp_evidence_url'] = 'https://firstratedata.com/about/FAQ'
            row['bar_interval_minutes'] = 30
            row['execution_status'] = 'NOT_VERIFIED_EXECUTABLE_OPEN'
            row['admission_status'] = 'NOT_ADMITTED'
            frames.append(row)
    result = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if result.duplicated(['target_label','session','source_blob']).any():
        raise ValueError('Duplicate output keys')
    result = result.sort_values(['session','target_label','source_blob']).reset_index(drop=True)
    parquet = DATA / 'azure_0930_gap_candidates.parquet'
    csv = DATA / 'azure_0930_gap_candidates.csv'
    result.to_parquet(parquet,index=False)
    result.to_csv(csv,index=False)
    output = {'status':'CANDIDATE_ROWS_EXPORTED_NOT_ADMITTED',
        'input_receipt_sha256':receipt_hash, 'script_sha256':sha(Path(__file__)),
        'publisher_faq_sha256':sha(DATA/'FirstRate_FAQ.html'),
        'rows':len(result), 'target_label_session_pairs':len(result[['target_label','session']].drop_duplicates()),
        'target_labels':result.target_label.nunique(), 'source_files':result.source_blob.nunique(),
        'session_min':result.session.min(), 'session_max':result.session.max(),
        'years':dict(sorted(Counter(result.signal_date.str[:4]).items())),
        'outputs':[{'path':str(p.relative_to(ROOT)), 'bytes':p.stat().st_size, 'sha256':sha(p)}
                   for p in [parquet,csv]],
        'limitations':rec['limitations'] + [
            'Current vendor FAQ says bar timestamps mark interval start; this old mirror has not been independently authenticated.',
            'A 09:30 thirty-minute bar open is the first observed trade within that interval, not proof of an auction/open-time fill.']}
    if sha(receipt_path) != receipt_hash:
        raise ValueError('Receipt changed during export')
    (OUT/'AZURE_PRICE_CANDIDATE_EXPORT.json').write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps({k:v for k,v in output.items() if k not in ['limitations']},indent=2))


if __name__ == '__main__':
    main()
