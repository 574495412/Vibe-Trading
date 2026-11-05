#!/usr/bin/env python3
"""Download only three columns from the pinned public panel; audit coverage, not returns."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import platform
import sys

import fsspec
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'open_source_ap'
DEST = DATA / 'Mom12m_projection.parquet'
RECEIPT = Path(__file__).resolve().parent / 'receipt.json'
REVISION = 'ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40'
URL = ('https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/'
       + REVISION + '/Firm%20Level%20Characteristics/Predictors.parquet')
EXPECTED_SIZE = 1934347395
FIELDS = ['permno', 'yyyymm', 'Mom12m']


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc).isoformat()
    rows_by_year = Counter()
    available_by_year = Counter()
    months = set()
    null_dates = null_permnos = total = 0
    tmp = DEST.with_suffix('.partial.parquet')
    with fsspec.open(URL, 'rb', block_size=1024 * 1024, cache_type='readahead') as stream:
        if stream.size != EXPECTED_SIZE:
            raise ValueError(f'unexpected pinned source size {stream.size}')
        pf = pq.ParquetFile(stream)
        schema = pf.schema_arrow
        for field in FIELDS:
            if field not in schema.names:
                raise ValueError('Missing field: ' + field)
        writer = None
        try:
            for group in range(pf.metadata.num_row_groups):
                table = pf.read_row_group(group, columns=FIELDS)
                if writer is None:
                    writer = pq.ParquetWriter(tmp, table.schema, compression='zstd')
                writer.write_table(table)
                dates = table['yyyymm'].to_pylist()
                ids = table['permno'].to_pylist()
                valid = table['Mom12m'].is_valid().to_pylist()
                for ym, sec_id, is_valid in zip(dates, ids, valid):
                    total += 1
                    null_permnos += sec_id is None
                    if ym is None:
                        null_dates += 1
                        continue
                    if ym % 100 < 1 or ym % 100 > 12:
                        raise ValueError(f'invalid yyyymm: {ym}')
                    months.add(ym)
                    yr = ym // 100
                    rows_by_year[yr] += 1
                    available_by_year[yr] += int(is_valid)
                print(f'row groups {group + 1}/{pf.metadata.num_row_groups}', flush=True)
        finally:
            if writer is not None:
                writer.close()
        if total != pf.metadata.num_rows:
            raise ValueError(f'row count mismatch {total} != {pf.metadata.num_rows}')
        source_columns = [{'name': f.name, 'type': str(f.type)} for f in schema]
        total_row_groups = pf.metadata.num_row_groups
    tmp.replace(DEST)
    result = {
        'retrieved_start_utc': started,
        'retrieved_end_utc': datetime.now(timezone.utc).isoformat(),
        'data_revision': REVISION,
        'source_url': URL,
        'source_size_bytes_remote': EXPECTED_SIZE,
        'source_whole_file_downloaded': False,
        'source_server_linked_etag_sha256_unverified': '8ed1aae86e820bfe0233dcc49d8bee057e087c64afabd3a15dbe016d96171edd',
        'remote_parquet_row_groups': total_row_groups,
        'remote_parquet_schema': source_columns,
        'projection_fields': FIELDS,
        'projection_path_relative_to_research': str(DEST.relative_to(ROOT)),
        'projection_size_bytes': DEST.stat().st_size,
        'projection_sha256': digest(DEST),
        'rows': total,
        'min_yyyymm': min(months),
        'max_yyyymm': max(months),
        'distinct_months': len(months),
        'null_permno': null_permnos,
        'null_yyyymm': null_dates,
        'rows_by_year': dict(sorted(rows_by_year.items())),
        'nonnull_mom12m_by_year': dict(sorted(available_by_year.items())),
        'python': sys.version,
        'platform': platform.platform(),
        'pyarrow': pa.__version__,
        'fsspec': fsspec.__version__,
        'local_documents': {p.name: {'sha256': digest(p), 'bytes': p.stat().st_size} for p in (DATA / 'SignalDoc.csv', DATA / 'DATASET_README.md', DATA / 'RELEASE_NOTES.md')},
        'limitations': ['source byte hash is server asserted; full source not downloaded or verified', 'projection is an Arrow-generated derivative, not original source bytes', 'no results, strategy returns or performance were calculated']
    }
    RECEIPT.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(f'projection {DEST}: {result["projection_size_bytes"]} bytes, sha256 {result["projection_sha256"]}', flush=True)
    print(f'rows {total}; min {result["min_yyyymm"]}; max {result["max_yyyymm"]}', flush=True)
    print(f'receipt {RECEIPT}', flush=True)


if __name__ == '__main__':
    main()
