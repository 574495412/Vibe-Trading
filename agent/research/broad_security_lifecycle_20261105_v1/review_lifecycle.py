"""Human-reviewed legal terms, bound to immutable original filing passages.

Not an automatic interpretation of 8-K headings, nor an execution event feed.
Amounts describe ordinary outside common shareholders, before withholding.
Document reportDate is deliberately NOT used as the merger effective date.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
CUTOFF = '2026-09-30'


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, value):
    with Path(p).open('x') as f:
        json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)
        f.write('\n')


# Ratios and gross dollars are decimal strings, not binary floats.
# The securities and all timing qualifications remain explicit in the output.
TERMS = [
    ('ANSS', '2025-07-17', 'MIXED_MERGER', '199.91', 'SNPS', '0.3399', [],
     ['0.3399', '$199.91'], 'Final adjusted terms; not the original 0.345 shares / $197 announcement.'),
    ('ATVI', '2023-10-13', 'CASH_MERGER', '95.00', None, None, [],
     ['$95.00'], 'Outside common shareholders; dissenting and excluded shares are outside this review.'),
    ('AVB', '2026-08-17', 'STOCK_MERGER', None, 'VMRK', '2.793', [],
     ['2.793', 'Vivmark Common Shares'], 'A claim on Vivmark shares, not an AVB split.'),
    ('CDAY', '2026-02-04', 'CASH_MERGER', '70.00', None, None, [],
     ['$70.00'], 'Held security was renamed DAY earlier; the 8-K reportDate is February 3, not the merger date.'),
    ('CMA', '2026-02-01', 'STOCK_MERGER', None, 'FITB', '1.8663', [],
     ['1.8663', 'Fifth Third Common Stock'], 'Sunday legal completion; do not infer a Sunday trading session.'),
    ('CTLT', '2024-12-18', 'CASH_MERGER', '63.50', None, None, [],
     ['$63.50'], ''),
    ('CTRA', '2026-05-07', 'STOCK_MERGER', None, 'DVN', '0.70', [],
     ['0.70', 'Devon Common Stock'], ''),
    ('DFS', '2025-05-18', 'STOCK_MERGER', None, 'COF', '1.0192', [],
     ['closing on May 18, 2025', '1.0192'], 'Legal completion May 18; halt before May 19 open. Filing date is not completion date.'),
    ('DISH', '2023-12-31', 'STOCK_MERGER', None, 'SATS', '0.350877', [],
     ['completion on December 31, 2023', '0.350877'], 'Class A maps to EchoStar Class A; Class B terms must not be substituted. SATS later became ECHO.'),
    ('EA', '2026-08-04', 'CASH_MERGER', '210.00', None, None, [],
     ['$210 per share in cash', 'halted after the close of trading on the Closing Date'], 'August 4 remains a possible trading day; merger clock and payout clock differ.'),
    ('HES', '2025-07-18', 'STOCK_MERGER', None, 'CVX', '1.025', [],
     ['1.025', 'common stock of Chevron'], ''),
    ('HOLX', '2026-04-07', 'CASH_AND_CONTINGENT_RIGHT', '76.00', None, None,
     [{'name': 'Hologic CVR', 'units_per_old_share': '1', 'value_usd': None}],
     ['$76.00 per Share', 'one (1) CVR'], 'CVR is retained as an unresolved asset; zero value is not established.'),
    ('IPG', '2025-11-26', 'STOCK_MERGER', None, 'OMC', '0.344', [],
     ['0.344', 'as of the open of trading on November 28, 2025'], 'November 27 is a market holiday; November 26 close is not dropped.'),
    ('JNPR', '2025-07-02', 'CASH_MERGER', '40.00', None, None, [],
     ['$40.00'], 'The 8-K also reports an earlier unrelated date; merger completion is July 2.'),
    ('K', '2025-12-11', 'CASH_MERGER', '83.50', None, None, [],
     ['$83.50'], 'The earlier 2023 WK Kellogg spin remains a separate event to account for.'),
    ('MRO', '2024-11-22', 'STOCK_MERGER', None, 'COP', '0.2550', [],
     ['0.2550'], 'Selected filing requests suspension but does not establish a precise intraday halt.'),
    ('PXD', '2024-05-03', 'STOCK_MERGER', None, 'XOM', '2.3234', [],
     ['2.3234'], 'ExxonMobil changes holding-company identity later in the research period.'),
    ('SEE', '2026-04-09', 'CASH_MERGER', '42.15', None, None, [],
     ['$42.15'], ''),
    ('WBA', '2025-08-28', 'CASH_AND_CONTINGENT_RIGHT', '11.45', None, None,
     [{'name': 'Divested Asset Proceed Right', 'units_per_old_share': '1', 'value_usd': None}],
     ['$11.45', 'one divested asset proceed right'], 'Retain proceeds right; $11.45 alone is incomplete consideration.'),
    ('WRK', '2024-07-05', 'MIXED_MERGER', '5.00', 'SW', '1', [],
     ['$5.00', 'one ordinary share'], 'Pre-merger SW history is Smurfit Kappa, not historical WestRock.'),
    ('SIVB', '2024-11-07', 'COMMON_CANCELLATION_NO_DISTRIBUTION', '0', None, None, [],
     ['No holders of Common Equity Interests', 'were canceled on the Effective Date'],
     'Zero distribution is established for old common at plan effectiveness, not at the March 2023 bank failure.'),
    ('QRVO', '2026-10-05', 'MIXED_MERGER', '32.50', 'SWKS', '0.960', [],
     ['0.960', '$32.50'], 'After research cutoff; no acquisition consideration may enter September 30 NAV.'),
    ('WBD', '2026-10-06', 'CASH_MERGER', '31.01666668', None, None, [],
     ['$31.01666668', 'On October 6, 2026'], 'After cutoff, includes ticking consideration. reportDate September 30 is not completion.'),
]

# Session-relative bounds from originals. "Requested" is preserved: it is not
# independent exchange proof of the actual halt timestamp.
HALTS = {
    'ANSS': ('2025-07-17', 'BEFORE_OPEN', 'REQUESTED', 'prior to the opening of trading on the Closing Date'),
    'ATVI': ('2023-10-13', 'BEFORE_OPEN', 'REQUESTED', 'prior to the open of trading on the Closing Date'),
    'AVB': ('2026-08-17', 'BEFORE_OPEN', 'REPORTED_COMPLETED', 'prior to the market open on August 17, 2026'),
    'CTLT': ('2024-12-18', 'BEFORE_OPEN', 'REPORTED_COMPLETED', 'suspended prior to the opening of trading on December 18, 2024'),
    'CTRA': ('2026-05-07', 'BEFORE_OPEN', 'REPORTED_COMPLETED', 'ceased being traded prior to the opening of the market on May 7, 2026'),
    'DFS': ('2025-05-19', 'BEFORE_OPEN', 'REQUESTED', 'before the market opens on NYSE on May 19, 2025'),
    'EA': ('2026-08-04', 'AFTER_CLOSE', 'REPORTED_COMPLETED', 'halted after the close of trading on the Closing Date'),
    'HES': ('2025-07-18', 'BEFORE_OPEN', 'REPORTED_COMPLETED', 'prior to the open of trading on July 18'),
    'HOLX': ('2026-04-07', 'BEFORE_OPEN', 'REQUESTED', 'prior to the opening of trading on April 7, 2026'),
    'IPG': ('2025-11-28', 'AT_OPEN', 'REQUESTED', 'as of the open of trading on November 28, 2025'),
    'JNPR': ('2025-07-02', 'BEFORE_OPEN', 'REQUESTED', 'prior to the opening of trading on the Closing Date'),
    'K': ('2025-12-11', 'BEFORE_OPEN', 'REPORTED_COMPLETED', 'halted prior to the opening of trading on the Closing Date'),
    'PXD': ('2024-05-03', 'BEFORE_OPEN', 'REQUESTED', 'prior to the opening of the market on May 3, 2024'),
    'SEE': ('2026-04-09', 'BEFORE_OPEN', 'REPORTED_COMPLETED', 'suspended prior to the opening of trading on NYSE on the Closing Date'),
    'WBA': ('2025-08-28', 'BEFORE_OPEN', 'REPORTED_COMPLETED', 'ceased trading on the Nasdaq effective prior to the opening of trading on August 28, 2025'),
    'WRK': ('2024-07-08', 'BEFORE_OPEN', 'REQUESTED', 'prior to the opening of trading on July 8, 2024'),
    'QRVO': ('2026-10-05', 'BEFORE_OPEN', 'REPORTED_COMPLETED', 'halted prior to the opening of trading on October 5, 2026'),
}


def evidence(source, needle):
    text_path = Path(source['text_file'])
    if sha(text_path) != source['text_sha256']:
        raise ValueError('Normalized source changed')
    text = text_path.read_text()
    start = text.find(needle)
    if start < 0:
        raise ValueError(f'Missing reviewed passage: {text_path.name}: {needle}')
    # Store exact offsets and a short target, not another full filing copy.
    return {'text_file': str(text_path), 'text_sha256': sha(text_path),
        'start': start, 'end': start + len(needle), 'needle': needle}


def source_ref(source):
    original = Path(source.get('source_file', source.get('file')))
    expected = source.get('source_sha256', source.get('sha256'))
    if sha(original) != expected:
        raise ValueError('Original source changed')
    accepted = source.get('filing', {}).get('acceptanceDateTime')
    available = (datetime.fromisoformat(accepted.replace('Z', '+00:00')) + timedelta(hours=1)).isoformat() if accepted else None
    return {'url': source['url'], 'file': str(original), 'sha256': expected,
        'accession': source.get('filing', {}).get('accessionNumber'),
        'accepted_at': accepted, 'research_available_at_with_one_hour_lag': available,
        'available_at_is_not_effective_at_or_delivery_at': True}


def base(symbol, date, kind, source, needles, note):
    return {'symbol': symbol, 'kind': kind, 'effective_date': date,
        'effective_at': None, 'effective_precision': 'DATE_ONLY',
        'after_research_cutoff': date > CUTOFF, 'source': source_ref(source),
        'evidence': [evidence(source, n) for n in needles], 'note': note,
        'cash_available_at': None, 'stock_available_at': None,
        'precise_effective_timestamp_verified': False, 'full_lifecycle_verified': False,
        'execution_admitted': False, 'accounting_values_are_gross_before_withholding': True,
        'review_method': 'HUMAN_PRIMARY_TEXT_REVIEW_WITH_MACHINE_PASSAGE_BINDING',
        'scope': 'SELECTED_MATERIAL_EVENT_NOT_COMPLETE_SECURITY_TIMELINE'}


def run():
    filings = read(HERE / 'legal_parsed.json')['filings']
    supplements = read(HERE / 'supplement_parsed.json')['sources']
    anchors = read(HERE.parent / 'broad_universe_source_audit_20261105_v1/anchor_security_links_v2.json')['members']

    def latest(symbol):
        return max((f for f in filings if symbol in f['labels']), key=lambda x: x['filing']['filingDate'])

    events = []
    for symbol, date, kind, cash, target, ratio, contingent, needles, note in TERMS:
        source = latest(symbol)
        event = base(symbol, date, kind, source, needles, note)
        event['source_issuer_cik'] = source['key'].split('__')[0]
        event['historical_issuer_cik'] = anchors[symbol].get('issuer_cik')
        event['old_share_class'] = 'CLASS_A_COMMON' if symbol == 'DISH' else 'COMMON'
        event['consideration'] = {'fixed_cash_usd_per_share': cash,
            'stock': None if target is None else {'symbol_at_event': target,
                'shares_per_old_share': ratio, 'share_class': 'CLASS_A_COMMON' if symbol == 'DISH' else 'COMMON',
                'fractional_entitlement': 'CASH_IN_LIEU_AMOUNT_AND_DELIVERY_UNRESOLVED'},
            'contingent_rights': contingent}
        event['old_common_terminates'] = True
        event['halt'] = None
        if symbol in HALTS:
            halt_date, phase, basis, needle = HALTS[symbol]
            event['halt'] = {'date': halt_date, 'session_phase': phase, 'basis': basis,
                'actual_exchange_timestamp_verified': False}
            event['evidence'].append(evidence(source, needle))
        events.append(event)

    # These existing-share histories must not receive the acquired company's ratio.
    rename_specs = [
        ('BK', '2026-05-21', 'BNY', supplements['BNY_ticker_announcement'],
         ['effective May 21, 2026'], 'Announced start date; later SEC cover corroborates BNY. Precise first-trade time not independently checked.'),
        ('MMC', '2026-01-14', 'MRSH', supplements['MMC_2025annual'],
         ["On January 14, the Company's stock ticker symbol on the NYSE changed to MRSH"], 'The annual report retrospectively confirms the actual ticker change.'),
        ('RE', '2023-07-10', 'EG', supplements['Everest_ticker_announcement'],
         ['effective on July 10, 2023'], 'Later quarterly report confirms the corporate-name effective date.'),
        ('EQR', '2026-08-18', 'VMRK', latest('EQR'),
         ['beginning on August 18, 2026', 'they continue to be valid and need not be exchanged'], 'Same existing EQR common shares; do not apply the AVB exchange ratio.'),
        ('PEAK', '2024-03-04', 'DOC', latest('PEAK'),
         ['Monday, March 4, 2024'], 'Acquirer adopted the acquired company ticker. The old DOC 0.674 ratio does not apply to old PEAK holdings.'),
    ]
    for symbol, date, target, source, needles, note in rename_specs:
        event = base(symbol, date, 'EXISTING_SHARE_TICKER_CHANGE', source, needles, note)
        event.update({'historical_issuer_cik': anchors[symbol].get('issuer_cik'), 'old_share_class': 'COMMON',
            'new_ticker': target, 'old_common_terminates': False, 'consideration': None,
            'price_splice_identity_and_units_verified': False})
        events.append(event)

    for symbol, date, new_cik, needles in [
        ('BLK', '2024-10-01', '0002012383', ['one share of common stock']),
        ('XOM', '2026-07-01', '0002115436', ['was automatically exchanged for one share of common stock']),
    ]:
        source = latest(symbol)
        event = base(symbol, date, 'HOLDING_COMPANY_SUCCESSION', source, needles,
            'Legal common-share succession; financial-statement history and price units require a separate temporal bridge.')
        event.update({'historical_issuer_cik': anchors[symbol].get('issuer_cik'), 'old_share_class': 'COMMON',
            'new_issuer_cik': new_cik, 'old_common_terminates': True,
            'consideration': {'fixed_cash_usd_per_share': None,
                'stock': {'symbol_at_event': symbol, 'shares_per_old_share': '1', 'share_class': 'COMMON',
                    'fractional_entitlement': 'NOT_CREATED_BY_ONE_FOR_ONE_EXCHANGE'}, 'contingent_rights': []}})
        events.append(event)

    source = latest('PARA')
    event = base('PARA', '2025-08-07', 'CLASS_B_ELECTION_MERGER', source,
        ['neither a cash or stock election was made by the holder thereof',
         'remained issued and outstanding as one (1) New Paramount Class B Share',
         'subject to a proration mechanism'],
        'Old PARA Class B first reorganizes into New Paramount Class B. Default/no election retains one new Class B share; Class A 1.5333 is inapplicable. Current PARA is an unrelated issuer.')
    event.update({'historical_issuer_cik': anchors['PARA'].get('issuer_cik'), 'new_issuer_cik': '0002041610',
        'old_share_class': 'CLASS_B_COMMON', 'old_common_terminates': True,
        'consideration': {'default_election': 'NO_ELECTION_STOCK', 'fixed_cash_usd_per_share': None,
            'stock': {'symbol_at_event': 'PSKY', 'shares_per_old_share': '1', 'share_class': 'CLASS_B_COMMON',
                'fractional_entitlement': 'NOT_CREATED_BY_ONE_FOR_ONE_EXCHANGE'}, 'contingent_rights': [],
            'optional_cash_election': {'gross_per_accepted_share_usd': '15.00', 'subject_to_proration': True,
                'proration_fraction': None, 'cash_election_not_assumed': True}},
        'later_ticker': 'SKYD', 'later_ticker_effective_date_verified': False,
        'price_splice_identity_and_units_verified': False})
    events.append(event)

    for symbol, date, name, needles in [
        ('FRC', '2023-05-01', 'FRC_receivership', ['First Republic Bank was closed', 'acquired all deposit accounts']),
        ('SBNY', '2023-03-12', 'SBNY_receivership', ['was closed today', 'as receiver']),
    ]:
        event = base(symbol, date, 'BANK_RECEIVERSHIP_NOT_SHARE_EXCHANGE', supplements[name], needles,
            'Deposit/asset transfer does not create acquirer common shares for old shareholders. OTC continuity and equity recovery remain unresolved.')
        event.update({'historical_issuer_cik': anchors[symbol].get('issuer_cik'), 'old_share_class': 'COMMON',
            'consideration': None, 'old_common_terminates': None, 'old_common_recovery_usd': None,
            'zero_recovery_not_assumed': True})
        events.append(event)

    expected = set(read(HERE / 'vendor_inventory.json')['members']) | {'BLK', 'XOM'}
    if {e['symbol'] for e in events} != expected or len(events) != len(expected):
        raise ValueError('Event review omitted or duplicated a target')
    save(HERE / 'lifecycle_events.json', {
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'research_cutoff': CUTOFF,
        'status': 'SELECTED_LEGAL_TERMS_REVIEWED_EXECUTION_CLOCKS_UNRESOLVED',
        'events': sorted(events, key=lambda x: x['symbol']), 'target_count': len(events),
        'counts': {'after_cutoff': sum(e['after_research_cutoff'] for e in events),
            'with_halt_bounds': sum(e.get('halt') is not None for e in events),
            'with_contingent_rights': sum(bool((e.get('consideration') or {}).get('contingent_rights')) for e in events),
            'precise_cash_or_share_delivery_verified': 0, 'execution_admitted': 0},
        'limitations': ['Selected material events are not a complete corporate-action history.',
            'A date or session bound is not an exact effective or broker delivery timestamp.',
            'Terms are ordinary outside common shareholders, not award/debt/preferred holders.',
            'Quoted amounts are gross and do not establish withholding or spendable cash.',
            'Observed price presence is not proof of tradability or correct price units.',
            'Current-vintage data is not an originally archived point-in-time market dataset.'],
        'inputs': {str(HERE / p): sha(HERE / p) for p in ['legal_parsed.json', 'supplement_parsed.json', 'vendor_inventory.json']},
        'code_sha256': sha(__file__), 'factor_returns_computed': False, 'orders_enabled': False,
    })
    print({'reviewed_targets': len(events), 'execution_admitted': 0,
        'future_events_not_applied': [e['symbol'] for e in events if e['after_research_cutoff']]})


if __name__ == '__main__':
    run()
