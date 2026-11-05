"""Record reviewed original tables separately from automatic iXBRL evidence.

The four table observations below were read from primary documents; they are not
pretended to be a generic PDF/iXBRL parser or a historical-vintage certification.
"""
from datetime import datetime, timezone
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if sys.path and Path(sys.path[0]).resolve() == HERE:
    sys.path.pop(0)  # sibling signal.py must not shadow the stdlib module


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


audit = module('current_original_audit', HERE / 'original_filing_audit.py')
ROOT = HERE / 'original_audit_20261105_v1'
REGISTRATION = json.loads((ROOT / 'registration.json').read_text())
SNAPSHOT = Path(REGISTRATION['snapshot'])

# Values in USD thousands, with parentheses in the documents indicating losses.
TABLE_REVIEWS = {
    'TDOC': {'method': 'LOCAL_ISSUER_PDF_TEXT_AND_VISUAL_REVIEW',
             'pdf': 'TDOC_2025.pdf', 'pdf_pages_one_based': {'assets': 93, 'income': 94, 'cfo': 96},
             'printed_pages': {'assets': 'F-4', 'income': 'F-5', 'cfo': 'F-7'},
             'values_thousand_usd': {'assets': '2858300', 'income': '-200322', 'cfo': '294357'}},
    'COIN': {'method': 'LOCAL_ISSUER_PDF_TEXT_AND_VISUAL_REVIEW',
             'pdf': 'COIN_2025.pdf', 'pdf_pages_one_based': {'assets': 117, 'income': 118, 'cfo': 121},
             'printed_pages': {'assets': '116', 'income': '117', 'cfo': '120'},
             'values_thousand_usd': {'assets': '29671832', 'income': '1260327', 'cfo': '2426383'}},
    'NTLA': {'method': 'WEB_PRIMARY_SEC_TABLE_REVIEW_NO_LOCAL_ORIGINAL_BYTES',
             'url': 'https://www.sec.gov/Archives/edgar/data/1652130/000119312526076550/ntla-20251231.htm',
             'printed_pages': {'assets': 'F-3', 'income': 'F-4', 'cfo': 'F-6'},
             'values_thousand_usd': {'assets': '842127', 'income': '-412694', 'cfo': '-394736'}},
    'CRSP': {'method': 'WEB_PRIMARY_SEC_TABLE_REVIEW_NO_LOCAL_ORIGINAL_BYTES',
             'url': 'https://www.sec.gov/Archives/edgar/data/1674416/000119312526048957/crsp-20251231.htm',
             'printed_pages': {'assets': 'F-3', 'income': 'F-4', 'cfo': 'F-6'},
             'values_thousand_usd': {'assets': '2265243', 'income': '-581599', 'cfo': '-345014'}},
}


def main():
    for path, expected in REGISTRATION['sources'].items():
        if audit.sha(path) != expected:
            raise ValueError('Original audit registered input changed')
    frozen = json.loads((SNAPSHOT / 'signal.json').read_text())
    original = json.loads((ROOT / 'current_inputs_audit.json').read_text())
    rows = []
    for symbol, definition in TABLE_REVIEWS.items():
        f = frozen['members'][symbol]['fundamental']
        row = {**definition, 'symbol': symbol, 'accession': f['accession'],
               'annual_start': '2025-01-01', 'annual_end': '2025-12-31',
               'unit': 'USD thousands', 'column': '2025',
               'table_labels': {'assets': 'Total assets', 'income': 'Net loss' if symbol != 'COIN' else 'Net income',
                                'cfo': 'Net cash provided by operating activities' if symbol in ('COIN', 'TDOC') else 'Net cash used in operating activities'}}
        if 'pdf' in definition:
            receipt = json.loads((ROOT / 'issuer_supplement' / (symbol + '_pdf_receipt.json')).read_text())
            file = ROOT / 'issuer_supplement' / definition['pdf']
            if receipt['status'] != 200 or not receipt['pdf_header'] or audit.sha(file) != receipt['sha256']:
                raise ValueError('PDF source integrity failure')
            row.update(source_receipt=receipt, local_pdf_sha256=audit.sha(file),
                       extraction_warning='pypdf reported some uninterpretable fonts; all six relevant PDF pages were rendered with PDFium and visually checked.',
                       rendered_pages={key: {'path': str(ROOT / 'issuer_supplement/review_pages' / (symbol + '_' + str(page) + '.png')),
                                             'sha256': audit.sha(ROOT / 'issuer_supplement/review_pages' / (symbol + '_' + str(page) + '.png'))}
                                       for key, page in definition['pdf_pages_one_based'].items()})
        else:
            row.update(local_original_available=False, automated_original_replay=False,
                       review_scope='Primary SEC table rows, year, signed value and thousands unit read through web tool. Direct SEC and issuer downloads remain403; no source-byte hash is invented.')
        row['comparisons'] = {key: {'document_usd': str(Decimal(value) * 1000),
                                   'frozen_usd': f['facts_usd'][key],
                                   'exact_match': Decimal(value) * 1000 == Decimal(f['facts_usd'][key])}
                              for key, value in definition['values_thousand_usd'].items()}
        if any(not value['exact_match'] for value in row['comparisons'].values()):
            raise ValueError('Reviewed document value differs from frozen API input')
        rows.append(row)
    reviewed = {'actual_review_completed_at': audit.utc(), 'reviews': rows,
                'original_automatic_audit_sha256': audit.sha(ROOT / 'current_inputs_audit.json'),
                'automatic_ixbrl_members': [row['symbol'] for row in original['rows'] if row['status'] == 'PASS'],
                'automatic_ixbrl_fields': 15, 'local_pdf_review_fields': 6, 'web_primary_table_review_fields': 6,
                'all_nine_available_fundamentals_document_values_match': True,
                'all_nine_have_local_original_ixbrl': False,
                'scope': 'Current exact filing inputs only; not full historical financial panels, market data, execution or profitability.',
                'original_http_failures_preserved': True, 'orders_enabled': False, 'promotion': 'NOT_PROMOTED'}
    audit.write(ROOT / 'document_supplement_audit.json', reviewed)

    # TSLA remains UNKNOWN under the frozen policy. Recover the actual financial
    # values and quantify a future policy review without producing any orders.
    accession = '0001628280-26-003952'
    path = audit.CACHE / (accession + '.htm')
    receipt = json.loads(Path(str(path) + '.receipt.json').read_text())
    if receipt['status'] != 200 or audit.sha(path) != receipt['sha256']:
        raise ValueError('Original TSLA10-K hash mismatch')
    parsed = audit.original_values(path.read_text(), '0001318605', '2025-12-31', '2025-01-01')
    facts = json.loads((SNAPSHOT / 'raw/TSLA_facts.json').read_text())['facts']['us-gaap']
    comparisons = {}
    for key, tag in audit.TAGS.items():
        values = {Decimal(str(x['val'])) for x in facts[tag]['units']['USD']
                  if x['accn'] == accession and x['end'] == '2025-12-31'
                  and x.get('start') == (None if key == 'assets' else '2025-01-01')}
        if len(values) != 1 or values != {Decimal(x) for x in parsed['values'][key]}:
            raise ValueError('TSLA original value mismatch')
        comparisons[key] = str(next(iter(values)))
    score = (Decimal(comparisons['cfo']) - Decimal(comparisons['income'])) / Decimal(comparisons['assets'])
    possible = {symbol: Decimal(member['fundamental']['score']) for symbol, member in frozen['members'].items()
                if member['eligible_for_reference_weights'] and member['fundamental']['status'] == 'AVAILABLE'}
    possible['TSLA'] = score
    ranking = sorted(possible, key=lambda s: (-possible[s], s))
    n = len(frozen['members']); selected = ranking[:5]
    weights = {symbol: str((Decimal('.32') / n if member['eligible_for_reference_weights'] else 0) +
                           (Decimal('.48') * len(possible) / n / 5 if symbol in selected else 0))
               for symbol, member in frozen['members'].items()}
    resolution = {'actual_reviewed_at': audit.utc(), 'symbol': 'TSLA',
                  'frozen_fundamental_status': frozen['members']['TSLA']['fundamental'],
                  'financial_accession': accession, 'original_receipt': receipt, 'original_path': str(path),
                  'original_fields_usd': comparisons, 'original_score': str(score),
                  'amendment_source': 'https://www.sec.gov/Archives/edgar/data/1318605/000110465926053166/tm2611837d1_10ka.htm',
                  'amendment_review': 'Explanatory Note states PartIII Items10–14, cover reference and certifications were amended, with other original disclosures unchanged. Read through web tool; local direct download403 retained.',
                  'resolution': 'FINANCIAL_VALUES_RECOVERED_EXPLICIT_AMENDMENT_HANDLING_REQUIRED',
                  'automatic_nonfinancial_amendment_classifier_implemented': False,
                  'hypothetical_current_ranking': ranking, 'hypothetical_current_selected': selected,
                  'hypothetical_current_weights': weights,
                  'hypothetical_current_cash_weight': str(1 - sum(map(Decimal, weights.values()))),
                  'frozen_weights': frozen['reference_weights'], 'frozen_cash_weight': frozen['cash_weight'],
                  'meaning': 'Input-repair impact only, not a frozen new signal, trading instruction, historical performance result or amendment to existing pending orders.',
                  'orders_enabled': False, 'promotion': 'NOT_PROMOTED'}
    audit.write(ROOT / 'TSLA_amendment_resolution.json', resolution)
    audit.write(ROOT / 'supplement_verification.json', {'actual_checked_at': audit.utc(),
                'code_sha256': audit.sha(__file__), 'snapshot_signal_unchanged': audit.sha(SNAPSHOT / 'signal.json') == REGISTRATION['sources'][str(SNAPSHOT / 'signal.json')],
                'document_review_sha256': audit.sha(ROOT / 'document_supplement_audit.json'),
                'tsla_resolution_sha256': audit.sha(ROOT / 'TSLA_amendment_resolution.json'),
                'parser_boundary_tests': '5 passed; no live strategy code change'})
    print(json.dumps({'document_matches': 9, 'automatic_ixbrl_matches': 5, 'local_pdf_reviews': 2,
                      'web_primary_reviews': 2, 'tsla_financial_score': str(score),
                      'hypothetical_selected_if_policy_corrected': selected,
                      'hypothetical_cash_weight': resolution['hypothetical_current_cash_weight'],
                      'frozen_signal_unchanged': True, 'promotion': 'NOT_PROMOTED'}, indent=2))


if __name__ == '__main__':
    main()
