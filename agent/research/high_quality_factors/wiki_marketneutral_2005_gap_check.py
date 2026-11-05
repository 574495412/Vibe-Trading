"""Exact-label coverage against an earlier, fixed 2005 open-gap receipt.

Data-only retrospective diagnostic: no identity, fills, returns or factor
signals are inferred, and no missing values are inserted into a replay.
"""
import argparse
from collections import Counter
from pathlib import Path
from zipfile import ZipFile
import json

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as csv

from research.high_quality_factors.wiki_marketneutral_inventory import EXPECTED, MEMBER, digest

RECEIPT_SHA = 'a739458a6066f50cefd08bed8e30d4f34da271e411b277a196af1c94564e4c3b'


def check(archive_path, receipt_path):
    archive_path, receipt_path = Path(archive_path), Path(receipt_path)
    if (archive_path.is_symlink() or receipt_path.is_symlink() or digest(archive_path) != EXPECTED
            or digest(receipt_path) != RECEIPT_SHA):
        raise ValueError('source bytes differ from pinned hashes')
    receipt = json.loads(receipt_path.read_bytes())
    expected = {}
    for month in receipt['months']:
        day = month['next_session']
        for label in month['source_labels']:
            if label['daily_open_category'] in ('missing_open', 'absent_row'):
                key = day, label['ticker']
                if key in expected:
                    raise ValueError('duplicate target label/date')
                expected[key] = label['daily_open_category']
    if len(expected) != 1579 or len({day for day, _ in expected}) != 12:
        raise ValueError('unexpected frozen targets')
    day_set = {pd.Timestamp(day) for day, _ in expected}
    label_set = {label for _, label in expected}
    found = Counter()
    positive = Counter()
    with ZipFile(archive_path) as archive:
        infos = archive.infolist()
        if len(infos) != 1 or infos[0].filename != MEMBER:
            raise ValueError('unexpected source archive')
        with archive.open(infos[0]) as source:
            reader = csv.open_csv(source, read_options=csv.ReadOptions(block_size=16 * 1024 * 1024),
                                  convert_options=csv.ConvertOptions(
                                      include_columns=['ticker', 'date', 'open'],
                                      column_types={'ticker': pa.string(), 'date': pa.date32(), 'open': pa.float64()}))
            for batch in reader:
                frame = batch.to_pandas()
                dates = pd.to_datetime(frame.date)
                selected = frame.loc[dates.isin(day_set) & frame.ticker.isin(label_set)].copy()
                if selected.empty:
                    continue
                for row in selected.itertuples(index=False):
                    key = pd.Timestamp(row.date).date().isoformat(), row.ticker
                    if key in expected:
                        found[key] += 1
                        if row.open is not None and np.isfinite(row.open) and row.open > 0:
                            positive[key] += 1
            if source.read(1) != b'':
                raise ValueError('source stream not fully consumed')
    if digest(archive_path) != EXPECTED or digest(receipt_path) != RECEIPT_SHA:
        raise ValueError('source changed during check')
    by_month = []
    for day in sorted(day_set):
        key_date = day.date().isoformat()
        keys = [key for key in expected if key[0] == key_date]
        by_month.append({'session': key_date, 'target_label_date_pairs': len(keys),
                         'no_exact_label_row': sum(found[key] == 0 for key in keys),
                         'unique_positive_open_row': sum(found[key] == positive[key] == 1 for key in keys),
                         'duplicate_or_nonpositive': sum(found[key] > 0 and not (found[key] == positive[key] == 1) for key in keys)})
    return {'status': 'NOT_ADMITTED_DATA_ONLY', 'source_sha256': EXPECTED, 'prior_receipt_sha256': RECEIPT_SHA,
            'target_label_date_pairs': len(expected),
            'unique_positive_open_row': sum(found[key] == positive[key] == 1 for key in expected),
            'no_exact_label_row': sum(found[key] == 0 for key in expected),
            'duplicate_or_nonpositive': sum(found[key] > 0 and not (found[key] == positive[key] == 1) for key in expected),
            'by_session': by_month,
            'limitations': ['Retrospective exact text matches are not permanent-security mappings.',
                            'WIKI mirror is not independent of existing Johnbrick WIKI-derived observations.',
                            'Positive opens are not proof of timing, tradability, correct raw basis or fills.',
                            'No factor scores, selection, returns or account performance were computed.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('prior_receipt', type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.archive, args.prior_receipt), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
