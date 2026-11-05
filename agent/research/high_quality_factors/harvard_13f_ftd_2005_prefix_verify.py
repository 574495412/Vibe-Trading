"""Independently cross-check aggregate prefix counts, never emit raw IDs."""
from collections import Counter, defaultdict
import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from research.high_quality_factors import harvard_13f_ftd_2005 as fixed
from research.high_quality_factors import harvard_13f_ftd_2005_prefix as sensitivity


def verify():
    prior = fixed.prior
    expected = {fixed.HARVARD: fixed.HARVARD_SHA, fixed.PRIOR_DETAIL: fixed.DETAIL_SHA,
                fixed.PROTOCOL: fixed.PROTOCOL_SHA, sensitivity.ADDENDUM: sensitivity.ADDENDUM_SHA,
                sensitivity.INITIAL: sensitivity.INITIAL_SHA,
                **{prior.DATA / name: digest for name, digest in prior.ARCHIVES.items()}}
    receipt_path = fixed.ROOT / 'HARVARD_13F_FTD_2005_PREFIX_RECEIPT.json'
    def check():
        if any(prior.digest(path) != sha for path, sha in expected.items()):
            raise ValueError('pinned source changed')
    check()
    receipt_bytes = receipt_path.read_bytes()
    receipt = json.loads(receipt_bytes)
    keys = {}
    for row in json.loads(fixed.PRIOR_DETAIL.read_text()):
        if row['category'] == 'one_nine_character_cusip':
            key = (row['candidate'], row['next_session'].replace('-', ''))
            if key in keys:
                raise ValueError('ambiguous target')
            keys[key] = row['signal_date']
    if len(keys) != 162:
        raise ValueError('target count differs')
    selected = defaultdict(list)
    for name in prior.ARCHIVES:
        with ZipFile(prior.DATA / name) as archive:
            for info in archive.infolist():
                with archive.open(info) as stream:
                    next(stream)
                    for raw in stream:
                        fields = raw.decode('ascii').rstrip('\r\n').split('|')
                        if len(fields) in (6, 7) and (fields[2], fields[0]) in keys:
                            selected[(fields[2], fields[0])].append(fields[1])
    if set(selected) != set(keys) or any(len(v) != 1 or len(v[0]) != 9 for v in selected.values()):
        raise ValueError('FTD literal reconstruction ambiguous')
    prefixes = {v[0][:8] for v in selected.values()}
    pf = pq.ParquetFile(fixed.HARVARD)
    first_filing = {}
    total_rows = 0
    for b in pf.iter_batches(batch_size=65536, columns=['cusip', 'rdate', 'fdate']):
        total_rows += b.num_rows
        mask = pc.and_kleene(pc.is_in(b.column('cusip'), value_set=pa.array(sorted(prefixes))),
                             pc.less(b.column('fdate'), 20060000))
        table = b.filter(pc.fill_null(mask, False)).to_pandas()
        if table.empty:
            continue
        for col in ('rdate', 'fdate'):
            pd.to_datetime(table[col].astype(str), format='%Y%m%d', errors='raise')
        table = table[table['rdate'] <= table['fdate']]
        for code, first in table.groupby('cusip')['fdate'].min().items():
            first_filing[code] = min(first_filing.get(code, first), first)
    counts = Counter()
    months = defaultdict(Counter)
    for key, signal in keys.items():
        first = first_filing.get(selected[key][0][:8])
        category = 'at_least_one_prior_prefix_match' if first is not None and first < int(signal.replace('-', '')) else 'no_prior_prefix_match'
        counts[category] += 1
        months[signal][category] += 1
    categories = ('at_least_one_prior_prefix_match', 'no_prior_prefix_match')
    result = {name: counts[name] for name in categories}
    per_month = {day: {name: values[name] for name in categories} for day, values in sorted(months.items())}
    if total_rows != pf.metadata.num_rows or result != receipt['counts'] or per_month != receipt['months']:
        raise ValueError('independent prefix counts differ')
    check()
    if receipt_path.read_bytes() != receipt_bytes:
        raise ValueError('receipt changed during check')
    return {'status': 'POST_HOC_NOT_ADMITTED', 'targets_checked': len(keys), 'counts': result,
            'method': 'minimum previous 13F filing date per exact eight-character prefix',
            'limitations': 'Only counts checked; no security identity or historical availability established.'}


if __name__ == '__main__':
    print(json.dumps(verify(), sort_keys=True, indent=2, allow_nan=False))
