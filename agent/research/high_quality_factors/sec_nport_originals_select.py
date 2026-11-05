"""Freeze the small original-filing spot-check selection; no market results."""
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
from research.high_quality_factors import sec_nport_2022q1_identity as source

BASE = Path(__file__).resolve().parent
PROTOCOL = BASE / 'SEC_NPORT_ORIGINALS_SAMPLE_PROTOCOL.md'
ADDENDUM = BASE / 'SEC_NPORT_2022Q1_EC_ADDENDUM.md'
ADDENDUM_SHA = '7173fb51bdb8279155693dd1eb427d111337f62b824b69ad736a31914b2268be'
EC_RECEIPT = BASE / 'SEC_NPORT_2022Q1_EC_RECEIPT.json'
EC_RECEIPT_SHA = 'bb5d2c0da531db06a802c258980725a082952a514e83d9ffd73d167f40301847'


def run():
    before = {str(p.relative_to(BASE)): source.digest(p) for p in [*source.EXPECTED, ADDENDUM, PROTOCOL]}
    if any(before[str(p.relative_to(BASE))] != v for p, v in source.EXPECTED.items()):
        raise ValueError('pinned inputs or prior protocol differ')
    if before[str(ADDENDUM.relative_to(BASE))] != ADDENDUM_SHA:
        raise ValueError('sensitivity protocol differs')
    if source.digest(EC_RECEIPT) != EC_RECEIPT_SHA:
        raise ValueError('prior sensitivity receipt differs')
    prior = json.loads(EC_RECEIPT.read_text())
    frame = pd.read_parquet(source.MEMBERS, columns=['ticker', 'start', 'end'])
    when = pd.Timestamp('2022-03-31')
    active = frame[(frame.start <= when) & (frame.end.isna() | (frame.end > when))]
    if active.ticker.isna().any() or active.ticker.duplicated().any():
        raise ValueError('ambiguous active labels')
    targets = set(active.ticker)
    with ZipFile(source.ARCHIVE) as archive:
        filings = {}
        for row in source.read_tsv(archive, 'SUBMISSION.tsv', {'ACCESSION_NUMBER', 'FILING_DATE', 'REPORT_DATE', 'SUB_TYPE'}):
            filed, report = source.as_date(row['FILING_DATE']), source.as_date(row['REPORT_DATE'])
            if (filed and report and row['SUB_TYPE'] in {'NPORT-P', 'NPORT-P/A'}
                    and date(2022, 1, 1) <= filed < when.date() and report <= filed):
                if row['ACCESSION_NUMBER'] in filings:
                    raise ValueError('duplicate filing accession')
                filings[row['ACCESSION_NUMBER']] = (filed.isoformat(), report.isoformat(), row['SUB_TYPE'])
        ids = defaultdict(set)
        for row in source.read_tsv(archive, 'IDENTIFIERS.tsv', {'HOLDING_ID', 'IDENTIFIER_TICKER'}):
            if row['IDENTIFIER_TICKER'] in targets:
                ids[row['HOLDING_ID']].add(row['IDENTIFIER_TICKER'])
        pairs = defaultdict(list)
        seen_matched_holdings = set()
        for row in source.read_tsv(archive, 'FUND_REPORTED_HOLDING.tsv', {'ACCESSION_NUMBER', 'HOLDING_ID', 'ISSUER_CUSIP', 'ASSET_CAT', 'ISSUER_NAME', 'ISSUER_TITLE'}):
            acc, hid, cusip = row['ACCESSION_NUMBER'], row['HOLDING_ID'], row['ISSUER_CUSIP']
            if hid in ids:
                if hid in seen_matched_holdings:
                    raise ValueError('duplicate matched holding ID')
                seen_matched_holdings.add(hid)
            if (acc in filings and hid in ids and row['ASSET_CAT'] == 'EC'
                    and len(cusip) == 9 and cusip != '000000000'):
                for ticker in ids[hid]:
                    pairs[ticker, cusip].append({'ticker': ticker, 'cusip': cusip, 'asset_category': row['ASSET_CAT'],
                                                'accession': acc, 'holding_id': hid, 'filing_date': filings[acc][0],
                                                'report_date': filings[acc][1], 'form': filings[acc][2],
                                                'issuer_name': row['ISSUER_NAME'], 'issuer_title': row['ISSUER_TITLE']})
        by_ticker = defaultdict(set)
        for ticker, cusip in pairs:
            by_ticker[ticker].add(cusip)
        observed = {'one_literal_nine_character_cusip': sum(len(c) == 1 for c in by_ticker.values()),
                    'multiple_literal_nine_character_cusips': sum(len(c) > 1 for c in by_ticker.values()),
                    'no_nine_character_cusip': len(targets - set(by_ticker))}
        if observed != prior['posthoc_ec_nonzero_classes']:
            raise ValueError('selected strata differ from prior sensitivity receipt')
        single = sorted(t for t, cs in by_ticker.items() if len(cs) == 1)[:3]
        multiple = sorted(t for t, cs in by_ticker.items() if len(cs) > 1)[:3]
        if len(single) != 3 or len(multiple) != 3:
            raise ValueError('required selection strata unavailable')
        chosen = []
        for group, names in [('one_value', single), ('multiple_values', multiple)]:
            for name in names:
                for cusip in sorted(by_ticker[name])[:1 if group == 'one_value' else 2]:
                    rows = pairs[name, cusip]
                    key = min((r['filing_date'], r['accession'], r['holding_id']) for r in rows)
                    first = [r for r in rows if (r['filing_date'], r['accession'], r['holding_id']) == key]
                    if len(first) != 1:
                        raise ValueError('selected holding key is ambiguous')
                    chosen.append({'group': group, **first[0]})
        selected_accessions = {r['accession'] for r in chosen}
        registrants = {}
        for row in source.read_tsv(archive, 'REGISTRANT.tsv', {'ACCESSION_NUMBER', 'CIK', 'REGISTRANT_NAME'}):
            acc = row['ACCESSION_NUMBER']
            if acc in selected_accessions:
                if acc in registrants:
                    raise ValueError('duplicate registrant accession')
                registrants[acc] = {'fund_cik': row['CIK'], 'registrant_name': row['REGISTRANT_NAME']}
        for row in chosen:
            if row['accession'] not in registrants:
                row['fund_cik'] = None
                row['registrant_name'] = None
            else:
                row.update(registrants[row['accession']])
    if {str(p.relative_to(BASE)): source.digest(p) for p in [*source.EXPECTED, ADDENDUM, PROTOCOL]} != before:
        raise ValueError('source or protocol changed during selection')
    if source.digest(EC_RECEIPT) != EC_RECEIPT_SHA:
        raise ValueError('prior sensitivity receipt changed during selection')
    return {'status': 'SELECTION_NOT_ADMITTED', 'input_sha256': before, 'target_labels': len(targets),
            'stratum_counts': {'one': sum(len(c) == 1 for c in by_ticker.values()),
                               'multiple': sum(len(c) > 1 for c in by_ticker.values())},
            'selection': chosen,
            'limitations': 'Retrospective filer assertions only; not authenticated security identity, historical version or execution.'}


if __name__ == '__main__':
    print(json.dumps(run(), sort_keys=True, indent=2, ensure_ascii=False))
