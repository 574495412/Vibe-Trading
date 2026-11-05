"""One-quarter SEC N-PORT exact-label diagnostic; never admit source data."""
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile
import csv
import json
import pandas as pd

BASE = Path(__file__).resolve().parent
ARCHIVE = BASE / 'data/sec_nport_2022q1/2022q1_nport.zip'
MEMBERS = BASE / 'data/sp500_20261031/membership_intervals.parquet'
PROTOCOL = BASE / 'SEC_NPORT_2022Q1_IDENTITY_PROTOCOL.md'
EXPECTED = {ARCHIVE: '9d28cad347e433f921e9154efd77c4f3755634d7c105a1dc0b9c3b72be69872e',
            MEMBERS: '1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0',
            PROTOCOL: '694e0c3be28fde6b0170f02aa9c7783a580600c9faaeb78b0fc8b525f0ba38e4'}


def digest(path):
    h = sha256()
    with path.open('rb') as src:
        for chunk in iter(lambda: src.read(4 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def read_tsv(archive, name, fields):
    """Read full selected members to EOF, checking ZIP CRC on completion."""
    with archive.open(name) as raw, TextIOWrapper(raw, encoding='utf-8-sig', newline='') as text:
        reader = csv.DictReader(text, delimiter='\t')
        if not reader.fieldnames or not fields <= set(reader.fieldnames) or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f'invalid {name} header')
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f'invalid {name} row')
            yield row


def as_date(value):
    try:
        return datetime.strptime(value, '%d-%b-%Y').date()
    except ValueError:
        return None


def run():
    for path, value in EXPECTED.items():
        if digest(path) != value:
            raise ValueError('pinned input or protocol hash mismatch')
    frame = pd.read_parquet(MEMBERS, columns=['ticker', 'start', 'end'])
    when = pd.Timestamp('2022-03-31')
    active = frame[(frame.start <= when) & (frame.end.isna() | (frame.end > when))]
    if active.ticker.isna().any() or active.ticker.duplicated().any():
        raise ValueError('ambiguous active membership labels')
    targets = set(active.ticker)
    if not targets or any(not isinstance(t, str) or not t for t in targets):
        raise ValueError('invalid target labels')
    date_min, date_end = datetime(2022, 1, 1).date(), when.date()
    counts = Counter()
    with ZipFile(ARCHIVE) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or not {'SUBMISSION.tsv', 'IDENTIFIERS.tsv', 'FUND_REPORTED_HOLDING.tsv'} <= set(names):
            raise ValueError('ambiguous or missing archive member')
        filings = {}
        seen_accessions = set()
        for row in read_tsv(archive, 'SUBMISSION.tsv', {'ACCESSION_NUMBER', 'FILING_DATE', 'REPORT_DATE', 'SUB_TYPE'}):
            counts['submission_rows'] += 1
            acc = row['ACCESSION_NUMBER']
            if not acc or acc in seen_accessions:
                raise ValueError('missing or duplicate submission accession')
            seen_accessions.add(acc)
            filed, report = as_date(row['FILING_DATE']), as_date(row['REPORT_DATE'])
            if filed is None or report is None:
                counts['submission_invalid_or_missing_dates'] += 1
                continue
            if row['SUB_TYPE'] not in {'NPORT-P', 'NPORT-P/A'} or not (date_min <= filed < date_end) or report > filed:
                continue
            filings[acc] = (filed, report, row['SUB_TYPE'])
        counts['eligible_filings'] = len(filings)
        by_holding = defaultdict(set)
        for row in read_tsv(archive, 'IDENTIFIERS.tsv', {'HOLDING_ID', 'IDENTIFIER_TICKER'}):
            counts['identifier_rows'] += 1
            ticker = row['IDENTIFIER_TICKER']
            if not ticker:
                counts['identifier_rows_without_ticker'] += 1
            if ticker in targets:
                if not row['HOLDING_ID']:
                    raise ValueError('matched ticker lacks holding ID')
                counts['matched_identifier_rows'] += 1
                by_holding[row['HOLDING_ID']].add(ticker)
        counts['matched_holding_ids_multiple_target_labels'] = sum(len(x) > 1 for x in by_holding.values())
        seen_holdings = set()
        cusips = defaultdict(set)
        matched_labels = set()
        for row in read_tsv(archive, 'FUND_REPORTED_HOLDING.tsv', {'ACCESSION_NUMBER', 'HOLDING_ID', 'ISSUER_CUSIP'}):
            counts['holding_rows'] += 1
            hid = row['HOLDING_ID']
            if hid not in by_holding:
                continue
            if hid in seen_holdings:
                raise ValueError('duplicate matched holding ID')
            seen_holdings.add(hid)
            if row['ACCESSION_NUMBER'] not in filings:
                continue
            counts['eligible_matched_holding_rows'] += 1
            c = row['ISSUER_CUSIP']
            if not c:
                counts['eligible_matched_holdings_empty_cusip'] += 1
            elif len(c) != 9:
                counts['eligible_matched_holdings_other_length_cusip'] += 1
            elif c == '000000000':
                counts['eligible_matched_holdings_nine_zeros'] += 1
            for ticker in by_holding[hid]:
                matched_labels.add(ticker)
                if len(c) == 9:
                    cusips[ticker].add(c)
        counts['matched_identifier_holdings_missing_from_holding_table'] = len(set(by_holding) - seen_holdings)
    classes = Counter('no_nine_character_cusip' if not cusips[t] else
                      'one_literal_nine_character_cusip' if len(cusips[t]) == 1 else
                      'multiple_literal_nine_character_cusips' for t in targets)
    counts['target_labels'] = len(targets)
    counts['target_labels_with_eligible_exact_ticker_observation'] = len(matched_labels)
    if sum(classes.values()) != len(targets):
        raise RuntimeError('target denominator mismatch')
    for path, value in EXPECTED.items():
        if digest(path) != value:
            raise ValueError('pinned input or protocol changed during diagnostic')
    return {'status': 'POST_HOC_NOT_ADMITTED', 'archive_sha256': EXPECTED[ARCHIVE],
            'membership_sha256': EXPECTED[MEMBERS], 'protocol_sha256': EXPECTED[PROTOCOL],
            'decision': '2022-03-31', 'counts': dict(sorted(counts.items())),
            'target_label_cusip_classes': dict(sorted(classes.items())),
            'limitations': 'Current retrospective fund reports; neither historic availability, security identity, tradeability, payment nor completeness is established.'}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, sort_keys=True))
