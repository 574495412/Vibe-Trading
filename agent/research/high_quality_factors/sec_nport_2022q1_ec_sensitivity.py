"""Post-hoc EC-only/zero-placeholder sensitivity on SEC filing observations."""
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZipFile
import json
import pandas as pd
from research.high_quality_factors import sec_nport_2022q1_identity as primary

BASE = Path(__file__).resolve().parent
ADDENDUM = BASE / 'SEC_NPORT_2022Q1_EC_ADDENDUM.md'
RECEIPT = BASE / 'SEC_NPORT_2022Q1_IDENTITY_RECEIPT.json'
HASHES = {**primary.EXPECTED, ADDENDUM: '7173fb51bdb8279155693dd1eb427d111337f62b824b69ad736a31914b2268be',
          RECEIPT: 'cea0be65128b92f850d85c9c5d56e034565097a73eee2f0d8589e51aa3bbac4f'}


def classify(targets, observations):
    """Count exact literal values only; observations=(ticker, category, CUSIP)."""
    categories, all_ids, selected_ids, selected_rows = Counter(), defaultdict(set), defaultdict(set), 0
    for ticker, category, cusip in observations:
        if ticker not in targets:
            raise ValueError('ticker outside fixed target set')
        categories[category or '<empty>'] += 1
        if len(cusip) == 9:
            all_ids[ticker].add(cusip)
        if category == 'EC' and len(cusip) == 9 and cusip != '000000000':
            selected_ids[ticker].add(cusip)
            selected_rows += 1
    def groups(items):
        out = Counter('no_nine_character_cusip' if not items[t] else
                      'one_literal_nine_character_cusip' if len(items[t]) == 1 else
                      'multiple_literal_nine_character_cusips' for t in targets)
        return dict(sorted(out.items()))
    return {'raw_asset_category_counts': dict(sorted(categories.items())),
            'primary_all_asset_classes': groups(all_ids),
            'posthoc_ec_nonzero_classes': groups(selected_ids),
            'posthoc_ec_nonzero_rows': selected_rows}


def run():
    if any(primary.digest(path) != digest for path, digest in HASHES.items()):
        raise ValueError('pinned input changed')
    prior = json.loads(RECEIPT.read_text())
    frame = pd.read_parquet(primary.MEMBERS, columns=['ticker', 'start', 'end'])
    day = pd.Timestamp('2022-03-31')
    active = frame[(frame.start <= day) & (frame.end.isna() | (frame.end > day))]
    if active.ticker.isna().any() or active.ticker.duplicated().any():
        raise ValueError('ambiguous target labels')
    targets = set(active.ticker)
    observations = []
    with ZipFile(primary.ARCHIVE) as archive:
        filings = set()
        for row in primary.read_tsv(archive, 'SUBMISSION.tsv', {'ACCESSION_NUMBER', 'FILING_DATE', 'REPORT_DATE', 'SUB_TYPE'}):
            filed, report = primary.as_date(row['FILING_DATE']), primary.as_date(row['REPORT_DATE'])
            if (filed and report and row['SUB_TYPE'] in {'NPORT-P', 'NPORT-P/A'}
                    and date(2022, 1, 1) <= filed < day.date() and report <= filed):
                filings.add(row['ACCESSION_NUMBER'])
        tickers = defaultdict(set)
        for row in primary.read_tsv(archive, 'IDENTIFIERS.tsv', {'HOLDING_ID', 'IDENTIFIER_TICKER'}):
            if row['IDENTIFIER_TICKER'] in targets:
                tickers[row['HOLDING_ID']].add(row['IDENTIFIER_TICKER'])
        for row in primary.read_tsv(archive, 'FUND_REPORTED_HOLDING.tsv', {'ACCESSION_NUMBER', 'HOLDING_ID', 'ISSUER_CUSIP', 'ASSET_CAT'}):
            if row['ACCESSION_NUMBER'] in filings and row['HOLDING_ID'] in tickers:
                observations.extend((ticker, row['ASSET_CAT'], row['ISSUER_CUSIP']) for ticker in tickers[row['HOLDING_ID']])
    result = classify(targets, observations)
    if result['primary_all_asset_classes'] != prior['target_label_cusip_classes']:
        raise ValueError('primary original classification changed')
    if any(primary.digest(path) != digest for path, digest in HASHES.items()):
        raise ValueError('pinned input changed during scan')
    return {'status': 'POST_HOC_NOT_ADMITTED', 'target_labels': len(targets),
            'primary_receipt_sha256': HASHES[RECEIPT], 'addendum_sha256': HASHES[ADDENDUM],
            **result, 'limitations': 'Filer-reported types and literal values are not verified security identities, historical versions or executions.'}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, sort_keys=True))
