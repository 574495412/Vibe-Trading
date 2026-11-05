#!/usr/bin/env python3
"""Audit dates and unique keys in the downloaded projection, without examining signal values."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import math
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'open_source_ap' / 'Mom12m_projection.parquet'
OUT = Path(__file__).resolve().parent / 'projection_validation.json'


def main():
    h = hashlib.sha256()
    with DATA.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    parquet = pq.ParquetFile(DATA)
    if parquet.schema_arrow.names != ['permno', 'yyyymm', 'Mom12m']:
        raise ValueError('unexpected projection schema')
    keys = set()
    months = set()
    finite_months = set()
    duplicates = nonfinite = null_signal = null_key = rows = 0
    valid_by_year = Counter()
    for batch in parquet.iter_batches(batch_size=100000):
        for sid, ym, value in zip(*(c.to_pylist() for c in batch.columns)):
            rows += 1
            if sid is None or ym is None:
                null_key += 1
                continue
            key = (int(sid), int(ym))
            if key in keys:
                duplicates += 1
            else:
                keys.add(key)
            months.add(ym)
            if value is None:
                null_signal += 1
            elif not math.isfinite(value):
                nonfinite += 1
            else:
                valid_by_year[ym // 100] += 1
                finite_months.add(ym)
    required = {100*y + m for y in range(2004, 2026) for m in range(1,13)}
    result = {'sha256': h.hexdigest(), 'schema': str(parquet.schema_arrow), 'rows': rows,
              'distinct_permno_month_keys': len(keys), 'duplicate_key_rows': duplicates,
              'null_key_rows': null_key, 'null_signal_rows': null_signal,
              'nonfinite_signal_rows_excluding_nulls': nonfinite,
              'missing_months_2004_2025': sorted(required - months),
              'min_finite_mom12m_month': min(finite_months),
              'max_finite_mom12m_month': max(finite_months),
              'missing_months_with_finite_mom12m_2004_2025': sorted(required - finite_months),
              'finite_signal_rows_2004_2025_by_year': {y: valid_by_year[y] for y in range(2004, 2026)}}
    OUT.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
