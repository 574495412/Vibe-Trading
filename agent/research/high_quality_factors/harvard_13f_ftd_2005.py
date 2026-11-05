"""Retrospective aggregate matching of public FTD text to Harvard 13F filings.

Never exports CUSIPs, fund identifiers, prices, holdings or strategy outcomes.
This diagnostic does not establish point-in-time security identity or admission.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from research.high_quality_factors import sec_ftd_2005_identity_audit as prior

ROOT = Path(__file__).resolve().parent
HARVARD = ROOT / 'data/harvard_13f_1999_2017/scrape_parsed.parquet'
PROTOCOL = ROOT / 'HARVARD_13F_FTD_2005_PROTOCOL.md'
PRIOR_DETAIL = prior.DATA / 'pairs.json'
HARVARD_SHA = 'ebda5aef51d4ec747a0a337c333f7a61de12a7c1facf8d042a8244443c1743e0'
PROTOCOL_SHA = '449d55e66084ecc41ade4abcbb431d8ba8d640c04b5bd55c21ae50436286ccdb'
DETAIL_SHA = 'd881f7f7083b0a7cb470a4f982efe2cf27c74fe4cf8d7ef2750ec1565c11a18a'


def valid_date(value):
    """Validate publisher's numeric YYYYMMDD without inferring intraday time."""
    if type(value) is not int or len(str(value)) != 8:
        raise ValueError('invalid 13F date')
    datetime.strptime(str(value), '%Y%m%d')
    return value


def recover_ftd_observations(targets, archives):
    """Recover literal CUSIPs only after the earlier trailer-validated audit."""
    result = prior.classify(targets, archives)
    old = json.loads(PRIOR_DETAIL.read_text())
    if result['pairs'] != old:
        raise ValueError('the 713 frozen FTD classifications differ')
    selected = [row for row in old if row['category'] == 'one_nine_character_cusip']
    if len(selected) != 162:
        raise ValueError('expected exactly 162 previously classified observations')
    wanted = {(row['candidate'], row['next_session']): row for row in selected}
    if len(wanted) != len(selected):
        raise ValueError('duplicate candidate and settlement key')
    found = defaultdict(list)
    for archive_path in archives:
        with ZipFile(archive_path) as archive:
            for info in archive.infolist():
                with archive.open(info) as stream:
                    next(stream)
                    for raw in stream:
                        fields = raw.decode('ascii').rstrip('\r\n').split('|')
                        if len(fields) not in (6, 7):
                            continue  # validated trailer, not a data record
                        day, cusip, symbol = fields[:3]
                        key = (symbol, f'{day[:4]}-{day[4:6]}-{day[6:8]}')
                        if key in wanted:
                            found[key].append(cusip)
    if set(found) != set(wanted) or any(len(v) != 1 or len(v[0]) != 9 for v in found.values()):
        raise ValueError('literal FTD reconstruction differs from prior classification')
    return [(row['signal_date'], found[(row['candidate'], row['next_session'])][0]) for row in selected]


def classify_matches(targets, records):
    """Classify target observations, retain duplicates but never print raw IDs."""
    by_cusip = defaultdict(list)
    duplicates = 0
    seen = set()
    for cik, cusip, rdate, fdate, filetype in records:
        if not isinstance(cusip, str) or len(cusip) != 9 or not isinstance(filetype, str):
            raise ValueError('invalid matching 13F record')
        valid_date(rdate)
        valid_date(fdate)
        if rdate > fdate:
            continue
        row = (cik, cusip, rdate, fdate, filetype)
        duplicates += row in seen
        seen.add(row)
        by_cusip[cusip].append((rdate, fdate))
    counts, months = Counter(), defaultdict(Counter)
    reporting_dates = set()
    for signal, cusip in targets:
        signal_int = int(signal.replace('-', ''))
        matches = [r for r in by_cusip[cusip] if r[1] < signal_int]
        category = 'at_least_one_prior_filing' if matches else 'no_prior_filing'
        counts[category] += 1
        months[signal][category] += 1
        reporting_dates.update(r[0] for r in matches)
    keys = ('at_least_one_prior_filing', 'no_prior_filing')
    return {'counts': {key: counts[key] for key in keys},
            'months': {day: {key: month[key] for key in keys} for day, month in sorted(months.items())},
            'distinct_report_dates': len(reporting_dates), 'duplicate_input_records': duplicates}


def main():
    files = {HARVARD: HARVARD_SHA, PROTOCOL: PROTOCOL_SHA, PRIOR_DETAIL: DETAIL_SHA,
             prior.TARGETS: prior.TARGET_SHA, prior.PROTOCOL: prior.PROTOCOL_SHA,
             prior.ADDENDUM: prior.ADDENDUM_SHA,
             **{prior.DATA / name: digest for name, digest in prior.ARCHIVES.items()}}
    def verify():
        if any(prior.digest(path) != digest for path, digest in files.items()):
            raise ValueError('pinned input mismatch')
    verify()
    code_hash = prior.digest(__file__)
    targets = recover_ftd_observations(json.loads(prior.TARGETS.read_text()),
                                       [prior.DATA / name for name in prior.ARCHIVES])
    pf = pq.ParquetFile(HARVARD)
    required = {'cik': pa.int64(), 'cusip': pa.string(), 'rdate': pa.int64(),
                'fdate': pa.int64(), 'filetype': pa.string()}
    if any(pf.schema_arrow.field(k).type != v for k, v in required.items()):
        raise ValueError('unexpected Harvard schema')
    values = pa.array(sorted({cusip for _, cusip in targets}), type=pa.string())
    rows, matches = 0, []
    for batch in pf.iter_batches(batch_size=131072, columns=list(required)):
        rows += batch.num_rows
        mask = pc.and_kleene(pc.is_in(batch.column('cusip'), value_set=values),
                             pc.less(batch.column('fdate'), pa.scalar(20060000, type=pa.int64())))
        matched = batch.filter(pc.fill_null(mask, False))
        for row in matched.to_pylist():
            matches.append((row['cik'], row['cusip'], row['rdate'], row['fdate'], row['filetype']))
    if rows != pf.metadata.num_rows:
        raise ValueError('full parquet scan did not match footer row count')
    result = classify_matches(targets, matches)
    verify()
    if prior.digest(__file__) != code_hash:
        raise ValueError('code changed during diagnostic')
    return {'status': 'POST_HOC_NOT_ADMITTED', 'target_pairs': len(targets),
            'source_sha256': HARVARD_SHA, 'source_rows_scanned': rows,
            'matching_cusip_rows_filed_before_2006': len(matches), 'protocol_sha256': PROTOCOL_SHA,
            'prior_classification_sha256': DETAIL_SHA, 'code_sha256': code_hash, **result,
            'limitations': ['CUSIP and ticker association is retrospective and not security identity.',
                            'Filing date is not an intraday timestamp or a historic-vintage guarantee.',
                            'Fund CIK identifies a manager, not the stock issuer.',
                            'No prices, returns, executable fills or economic admission are established.']}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True, indent=2, allow_nan=False))
