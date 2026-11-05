"""Post-hoc eight-character prefix sensitivity, never an identity mapping."""
from collections import Counter, defaultdict
import json

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from research.high_quality_factors import harvard_13f_ftd_2005 as strict

ROOT = strict.ROOT
ADDENDUM = ROOT / 'HARVARD_13F_FTD_2005_PREFIX_ADDENDUM.md'
INITIAL = ROOT / 'HARVARD_13F_FTD_2005_RECEIPT.json'
ADDENDUM_SHA = '01aca64cd1b9eab2a2253c1ca1ec998b07b9a9f94bf78c5d14dc9ea9799d7ab8'
INITIAL_SHA = '48077c7ddf48b382c60dfafcec49e37dfd6d0171710cfc38f8c96d1d26029f96'


def classify_prefixes(targets, records):
    """Count prior filings without exporting prefixes or identifying records."""
    full_by_prefix = defaultdict(set)
    for signal, literal in targets:
        if not isinstance(literal, str) or len(literal) != 9:
            raise ValueError('expected literal nine-character FTD observation')
        full_by_prefix[literal[:8]].add(literal)
    by_prefix = defaultdict(list)
    for prefix, report, filing in records:
        if not isinstance(prefix, str) or len(prefix) != 8:
            raise ValueError('expected eight-character Harvard text')
        strict.valid_date(report)
        strict.valid_date(filing)
        if report <= filing:
            by_prefix[prefix].append((report, filing))
    counts, months, reports = Counter(), defaultdict(Counter), set()
    for signal, literal in targets:
        before = [r for r in by_prefix[literal[:8]] if r[1] < int(signal.replace('-', ''))]
        status = 'at_least_one_prior_prefix_match' if before else 'no_prior_prefix_match'
        counts[status] += 1
        months[signal][status] += 1
        reports.update(r[0] for r in before)
    collisions = {prefix for prefix, literals in full_by_prefix.items() if len(literals) > 1}
    names = ('at_least_one_prior_prefix_match', 'no_prior_prefix_match')
    return {'counts': {name: counts[name] for name in names},
            'months': {day: {name: value[name] for name in names} for day, value in sorted(months.items())},
            'distinct_report_dates': len(reports), 'conflicting_full_literal_prefixes': len(collisions),
            'observations_with_conflicting_full_literal_prefixes': sum(v[:8] in collisions for _, v in targets)}


def main():
    prior = strict.prior
    files = {strict.HARVARD: strict.HARVARD_SHA, strict.PROTOCOL: strict.PROTOCOL_SHA,
             strict.PRIOR_DETAIL: strict.DETAIL_SHA, ADDENDUM: ADDENDUM_SHA, INITIAL: INITIAL_SHA,
             prior.TARGETS: prior.TARGET_SHA, prior.PROTOCOL: prior.PROTOCOL_SHA,
             prior.ADDENDUM: prior.ADDENDUM_SHA,
             **{prior.DATA / name: digest for name, digest in prior.ARCHIVES.items()}}
    def verify():
        if any(prior.digest(path) != digest for path, digest in files.items()):
            raise ValueError('fixed input hash mismatch')
    verify()
    code_hash = prior.digest(__file__)
    targets = strict.recover_ftd_observations(json.loads(prior.TARGETS.read_text()),
                                              [prior.DATA / name for name in prior.ARCHIVES])
    pf = pq.ParquetFile(strict.HARVARD)
    required = {'cusip': pa.string(), 'rdate': pa.int64(), 'fdate': pa.int64()}
    if any(pf.schema_arrow.field(k).type != v for k, v in required.items()):
        raise ValueError('unexpected Harvard schema')
    values = pa.array(sorted({cusip[:8] for _, cusip in targets}), type=pa.string())
    records, total = [], 0
    for batch in pf.iter_batches(batch_size=131072, columns=list(required)):
        total += batch.num_rows
        mask = pc.and_kleene(pc.is_in(batch.column('cusip'), value_set=values),
                             pc.less(batch.column('fdate'), pa.scalar(20060000, type=pa.int64())))
        for row in batch.filter(pc.fill_null(mask, False)).to_pylist():
            records.append((row['cusip'], row['rdate'], row['fdate']))
    if total != pf.metadata.num_rows:
        raise ValueError('parquet scan incomplete')
    result = classify_prefixes(targets, records)
    verify()
    if prior.digest(__file__) != code_hash:
        raise ValueError('code changed during scan')
    return {'status': 'POST_HOC_NOT_ADMITTED', 'target_pairs': len(targets),
            'harvard_source_sha256': strict.HARVARD_SHA, 'harvard_rows_scanned': total,
            'matched_prefix_rows_before_2006': len(records), 'strict_receipt_sha256': INITIAL_SHA,
            'addendum_sha256': ADDENDUM_SHA, 'code_sha256': code_hash, **result,
            'limitations': ['Eight-character matching is not a validated identity or check digit.',
                            'Retrospective extracts and date-only filings do not prove information availability.',
                            'No factor, price, account, trade or return is evaluated.']}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True, indent=2, allow_nan=False))
