"""Retrospective exact-text opening-price coverage, not a security join."""
from collections import Counter
from datetime import date
from hashlib import sha256
from pathlib import Path
import json
import math

import pyarrow as pa
import pyarrow.dataset as ds

BASE = Path(__file__).resolve().parent
SOURCE = BASE / 'data/multivenue_7291a3/us_equities_daily.parquet'
PRIOR = BASE / 'HF_2005_OPEN_SUPPLEMENT_RECEIPT.json'
PROTOCOL = BASE / 'MULTIVENUE_US_OPEN_COVERAGE_PROTOCOL.md'
SOURCE_SHA = 'e0e09c9a47699f77f310b1318998d4a00e6b3693538a06c05ff82aa50ade3c20'
PRIOR_SHA = 'a739458a6066f50cefd08bed8e30d4f34da271e411b277a196af1c94564e4c3b'


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('missing or symlink input')
    h = sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def classify(targets, rows):
    """Return aggregate categories only; no implied identity or fills."""
    if len(set(targets)) != len(targets):
        raise ValueError('duplicate target')
    counts, positives = Counter(), Counter()
    keys = set(targets)
    for day, ticker, opening in rows:
        key = (day, ticker)
        if key in keys:
            counts[key] += 1
            if opening is not None and math.isfinite(opening) and opening > 0:
                positives[key] += 1
    def summary(group):
        return {'target_pairs': len(group),
                'no_exact_row': sum(counts[k] == 0 for k in group),
                'unique_positive_open_row': sum(counts[k] == positives[k] == 1 for k in group),
                'duplicate_or_invalid': sum(counts[k] > 0 and not (counts[k] == positives[k] == 1) for k in group)}
    by_date = [{'session': day.isoformat(), **summary([k for k in targets if k[0] == day])}
               for day in sorted({k[0] for k in targets})]
    return summary(targets), by_date


def main():
    protocol_sha = digest(PROTOCOL)
    if digest(SOURCE) != SOURCE_SHA or digest(PRIOR) != PRIOR_SHA:
        raise ValueError('pinned source mismatch')
    prior = json.loads(PRIOR.read_bytes())
    targets = []
    for month in prior['months']:
        session = date.fromisoformat(month['next_session'])
        targets.extend((session, label['ticker']) for label in month['source_labels']
                       if label['daily_open_category'] in ('missing_open', 'absent_row'))
    if len(targets) != 1579 or len(set(targets)) != 1579 or len({d for d, _ in targets}) != 12:
        raise ValueError('unexpected previously recorded target set')
    dataset = ds.dataset(SOURCE, format='parquet')
    ticker_type = dataset.schema.field('ticker').type
    if not ((pa.types.is_dictionary(ticker_type) and pa.types.is_string(ticker_type.value_type))
            or pa.types.is_string(ticker_type)):
        raise ValueError('unknown source ticker type')
    expected = pa.schema([('date', pa.date32()), ('open', pa.float64())])
    if any(dataset.schema.field(f.name).type != f.type for f in expected):
        raise ValueError('unknown source field type')
    dates = sorted({d for d, _ in targets})
    tickers = sorted({t for _, t in targets})
    table = dataset.to_table(columns=['date', 'ticker', 'open'],
                             filter=ds.field('date').isin(dates) & ds.field('ticker').isin(tickers))
    rows = zip(table.column('date').to_pylist(), table.column('ticker').to_pylist(), table.column('open').to_pylist())
    summary, sessions = classify(targets, rows)
    if digest(SOURCE) != SOURCE_SHA or digest(PRIOR) != PRIOR_SHA or digest(PROTOCOL) != protocol_sha:
        raise ValueError('input changed during analysis')
    print(json.dumps({'status': 'NOT_ADMITTED', 'source_sha256': SOURCE_SHA, 'prior_receipt_sha256': PRIOR_SHA,
                      'protocol_sha256': protocol_sha, **summary, 'by_session': sessions,
                      'limitations': ['Text and date matches do not establish security identity or prices available at the time.',
                                      'Underlying provider, price basis and independent provenance are not established.',
                                      'No source substitution, signal, strategy or account return was calculated.']},
                     indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
