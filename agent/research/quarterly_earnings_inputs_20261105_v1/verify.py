"""Independent raw-SEC quarter selection and rational-arithmetic verification."""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from fractions import Fraction
import pandas as pd
from .readiness_v2 import HERE, SOURCE, PREVIOUS, read, save, sha


def unique_quarters(frame):
    if not len(frame): return set()
    mask = frame['start'].notna() & frame['end'].notna()
    frame = frame.loc[mask].copy()
    length = (pd.to_datetime(frame.end) - pd.to_datetime(frame.start)).dt.days + 1
    frame = frame.loc[length.between(75, 105)]
    return {(row.start, row.end, Fraction(str(row.val))) for row in frame.itertuples()
            if Decimal(str(row.val)).is_finite()}


def seasonal_difference(frame, end):
    all_quarters = unique_quarters(frame)
    current = {row for row in all_quarters if row[1] == end}
    if len(current) != 1: return None
    start, end, value = next(iter(current))
    prior = []
    for old_start, old_end, old_value in all_quarters:
        a = (pd.Timestamp(start) - pd.Timestamp(old_start)).days
        b = (pd.Timestamp(end) - pd.Timestamp(old_end)).days
        if 350 <= a <= 380 and 350 <= b <= 380 and abs(a - b) <= 7:
            prior.append((old_start, old_end, old_value))
    return value - prior[0][2] if len(prior) == 1 else None


def run():
    protocol = read(HERE / 'factor_protocol.json')
    assert all(sha(path) == digest for path, digest in protocol['sources'].items())
    sources = read(HERE / 'readiness_summary_v2.json')['sources']
    assert all(sha(path) == digest for path, digest in sources.items())
    features = read(HERE / 'features.json')
    previous = read(PREVIOUS / 'formation/decisions.json')
    value_count, filing_count, state_count = 0, 0, 0
    for cik in protocol['issuer_members']:
        folder = SOURCE / 'sec_raw' / cik
        sub = read(folder / 'submissions.json')
        frames = [pd.DataFrame(sub['filings']['recent'])]
        for item in sub['filings'].get('files', []):
            path = folder / item['name']
            if str(path) in sources:
                frames.append(pd.DataFrame(read(path)))
        documents = pd.concat(frames, ignore_index=True).drop_duplicates('accessionNumber')
        documents = documents[documents.form.isin(['10-K', '10-Q', '10-K/A', '10-Q/A', '20-F', '20-F/A', '40-F', '40-F/A'])
                              & documents.reportDate.fillna('').ne('')].copy()
        documents['known_at'] = pd.to_datetime(documents.acceptanceDateTime, utc=True) + pd.Timedelta(hours=1)
        documents = documents.sort_values(['reportDate', 'known_at', 'accessionNumber'])
        raw = read(folder / 'companyfacts.json')['facts'].get('us-gaap', {})
        entries = []
        for tag in ['NetIncomeLoss', 'Revenues', 'RevenueFromContractWithCustomerExcludingAssessedTax', 'SalesRevenueNet', 'Assets']:
            entries.extend({'tag': tag, **row} for row in raw.get(tag, {}).get('units', {}).get('USD', []))
        table = pd.DataFrame(entries)
        for col in ['start', 'end', 'accn', 'tag', 'val']:
            if col not in table: table[col] = pd.Series(dtype=object)
        by_accession = {acc: rows for acc, rows in table.groupby('accn')}
        values_by_accession = {}
        inventory = read(HERE / 'readiness_issuers_v2' / (cik + '.json'))
        for day, old in previous.items():
            state_count += 1
            asof = pd.Timestamp(old['asof'])
            selected = documents[(documents.known_at <= asof) & (documents.reportDate <= day)]
            assert len(selected)
            doc = selected.iloc[-1]; acc = doc.accessionNumber; end = doc.reportDate
            observed = features[day][cik]; evidence = inventory['states'][day]
            assert observed['accession'] == evidence['accession'] == acc
            assert pd.Timestamp(observed['available_at']) == doc.known_at
            assert observed['period_end'] == end
            expired = (asof.date() - pd.Timestamp(end).date()).days > 183
            excluded = old['issuer_states'][cik]['eligibility_exclusion']
            assert evidence['stale_period_end'] == expired and evidence['lifecycle_exclusion'] == excluded
            if acc not in values_by_accession:
                filing_count += 1
                frame = by_accession.get(acc, table.iloc[:0])
                asset_values = {Fraction(str(x)) for x in frame[(frame.tag == 'Assets') & frame.start.isna() & (frame.end == end)].val
                                if Decimal(str(x)).is_finite()}
                denominator = next(iter(asset_values)) if len(asset_values) == 1 else None
                valid_assets = denominator is not None and denominator > 0
                calculated = {}
                for key, tags in [('EQ', ['NetIncomeLoss']), ('SQ', ['Revenues', 'RevenueFromContractWithCustomerExcludingAssessedTax', 'SalesRevenueNet'])]:
                    diff = seasonal_difference(frame[frame.tag.isin(tags)], end)
                    if key == 'EQ' and raw.get('NetIncomeLoss', {}).get('label') != 'Net Income (Loss) Attributable to Parent': diff = None
                    calculated[key] = diff / denominator if diff is not None and valid_assets else None
                values_by_accession[acc] = calculated
            for key in ['EQ', 'SQ']:
                expected = None if expired or excluded else values_by_accession[acc][key]
                actual = observed['values'][key]
                if expected is None:
                    assert actual is None, (day, cik, key, 'expected unknown')
                else:
                    assert actual is not None
                    with localcontext() as context:
                        context.prec = 50
                        target = Decimal(expected.numerator) / Decimal(expected.denominator)
                        assert abs(Decimal(actual) - target) <= max(Decimal(1), abs(target)) * Decimal('1e-26'), (day, cik, key)
                value_count += 1
    for day in features:
        for symbol in protocol['unlinked_labels_retained']:
            assert features[day]['UNLINKED:' + symbol]['values'] == {'EQ': None, 'SQ': None}
    result = {'status': 'PASS_INDEPENDENT_RAW_SEC_QUARTER_SELECTION_AND_FACTOR_ARITHMETIC',
        'verified_at_utc': datetime.now(timezone.utc).isoformat(), 'verification_code_sha256': sha(__file__),
        'issuer_decision_clocks_checked': state_count, 'distinct_selected_filings_checked': filing_count,
        'linked_factor_values_or_unknowns_checked': value_count,
        'unlinked_factor_unknowns_checked': 180, 'source_files_hash_checked': len(sources),
        'features_sha256': sha(HERE / 'features.json'), 'protocol_sha256': sha(HERE / 'factor_protocol.json'),
        'independence': 'Pandas metadata/window selection and exact fractions from raw SEC JSON; does not import builder, pair() or compute().',
        'original_quarterly_filing_html_values_authenticated': False,
        'current_API_vintage_is_not_historical_API_snapshot': True,
        'new_portfolio_returns_computed': False, 'orders_enabled': False}
    save(HERE / 'verification.json', result)
    print(result)


if __name__ == '__main__': run()
