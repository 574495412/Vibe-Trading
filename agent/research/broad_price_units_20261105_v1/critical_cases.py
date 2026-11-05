"""Source-bound counterexamples to treating provider adjustments as holdings."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import csv
import pandas as pd
from .inventory import HERE, LIFE, read, save, sha


def run():
    originals = read(HERE / 'filings_parsed.json')['filings']
    exhibits = read(HERE / 'exhibits_parsed.json')['exhibits']
    by_key = {r['key']: r for r in originals + exhibits}

    def proof(key, needles):
        row = by_key[key]
        if sha(row['file']) != row['source_sha256'] or sha(row['text_file']) != row['text_sha256']:
            raise ValueError('Primary evidence changed')
        text = Path(row['text_file']).read_text()
        spans = []
        for needle in needles:
            start = text.find(needle)
            if start < 0:
                raise ValueError('Missing manually reviewed passage: ' + key + ': ' + needle)
            spans.append({'needle': needle, 'start': start, 'end': start + len(needle)})
        accepted = row['filing']['acceptanceDateTime']
        return {'key': key, 'url': row['url'], 'file': row['file'], 'sha256': row['source_sha256'],
            'text_file': row['text_file'], 'text_sha256': row['text_sha256'], 'passages': spans,
            'accepted_at': accepted,
            'research_available_at_with_one_hour_lag': (datetime.fromisoformat(accepted.replace('Z', '+00:00')) + timedelta(hours=1)).isoformat()}

    hon = proof('0000773840__0000773840-26-000084', [
        'Effective as of 12:01 a.m., New York City time, on June 29, 2026',
        'one share of Aerospace Common Stock for every two shares of Company Common Stock',
        'At 12:02 a.m., New York City time, on June 29, 2026',
        'were automatically combined into one share of Company Common Stock'])
    len_announcement = proof('0000920760__0001193125-25-009205__d913968dex991.htm', [
        'On February 7, 2025', 'January 21, 2025', 'settle after the record date'])
    len_completion = proof('0000920760__0001193125-25-022309__d933374dex991.htm', [
        'Prior to the open of trading on the New York Stock Exchange today',
        'for each two shares of Lennar Class A or Class B common stock', 'Fractional shares'])
    ctva = proof('0001755672__0001193125-26-414490', [
        'At 12:03 a.m., New York City time, on October 1, 2026'])
    ctva_announcement = proof('0001755672__0001193125-26-391369__d71834dex991.htm', [
        'one share of Vylor common stock for every share of Corteva common stock'])
    with (LIFE / 'github_source/spinoffs.csv').open() as f:
        spin = next(r for r in csv.DictReader(f) if r['ticker'] == 'LEN' and r['ex_date'] == '2025-01-21')
    source = pd.read_parquet(HERE / 'release_subset.parquet', filters=[('ticker', '==', 'LEN')]).set_index('date')
    adjusted_change = float(source.loc['2025-01-21', 'adj_close'] / source.loc['2025-01-17', 'adj_close'] - 1)
    future_mark_change = (float(spin['parent_close']) + float(spin['ratio']) * float(spin['spinco_close'])) / float(spin['parent_prev_close']) - 1
    if abs(adjusted_change - future_mark_change) > 1e-10:
        raise ValueError('Publisher adjustment no longer matches the reviewed future-mark example')
    ny = ZoneInfo('America/New_York')
    time_utc = lambda d, h, m: datetime.fromisoformat(d).replace(hour=h, minute=m, tzinfo=ny).astimezone(timezone.utc).isoformat()
    cases = [
        {'symbol': 'HON', 'date': '2026-06-29', 'kind': 'COMPOUND_SPIN_AND_REVERSE_SPLIT',
         'provider_price_factor': '0.9535', 'legal_sequence': [
             {'effective_at': time_utc('2026-06-29', 0, 1), 'kind': 'STOCK_DISTRIBUTION', 'child': 'HONA',
              'child_shares_per_pre_action_parent_share': '1/2', 'parent_shares_remain': '1'},
             {'effective_at': time_utc('2026-06-29', 0, 2), 'kind': 'REVERSE_SPLIT', 'symbol': 'HON',
              'parent_shares_per_pre_split_parent_share': '1/2'}],
         'economic_identity_before_fractional_cash_in_lieu': 'Each old HON share becomes 1/2 HON plus 1/2 HONA.',
         'ordering_error_to_avoid': 'Applying the reverse split first then using post-split quantity for the distribution would wrongly grant only 1/4 HONA per old HON.',
         'fractional_cash_in_lieu_and_broker_delivery_at': None, 'evidence': [hon]},
        {'symbol': 'LEN', 'date': '2025-01-21', 'kind': 'FUTURE_PRICE_USED_IN_PUBLISHER_ADJUSTED_CLOSE',
         'record_date': '2025-01-21', 'issuer_distribution_date': '2025-02-07',
         'distribution_bound': 'BEFORE_NYSE_OPEN_2025_02_07', 'broker_sellable_at': None,
         'default_child_class': 'MILLROSE_CLASS_A', 'child_shares_per_parent_share': '1/2',
         'taxable_distribution': True, 'optional_class_B_election_not_assumed': True,
         'publisher_ex_date': spin['ex_date'], 'publisher_first_regular_way_child_close': spin['spinco_close'],
         'publisher_adjusted_close_event_change': adjusted_change,
         'component_identity_using_future_child_price': future_mark_change,
         'finding': 'The adjusted-close event change includes the February 7 first regular-way child close on January 21; that price was not then observable. This is an input-causality counterexample, not a strategy result.',
         'metadata_source': str(LIFE / 'github_source/spinoffs.csv'), 'metadata_sha256': sha(LIFE / 'github_source/spinoffs.csv'),
         'publisher_adjustment_code_source': str(LIFE / 'github_source/compute_adjusted.py.txt'),
         'publisher_adjustment_code_sha256': sha(LIFE / 'github_source/compute_adjusted.py.txt'),
         'evidence': [len_announcement, len_completion]},
        {'symbol': 'CTVA', 'date': '2026-10-01', 'kind': 'POST_CUTOFF_SPIN_PRICE_BASIS',
         'effective_at': time_utc('2026-10-01', 0, 3), 'provider_price_factor': '6.665',
         'child': 'VYLR', 'child_shares_per_parent_share': '1', 'parent_shares_remain': '1',
         'after_account_cutoff': True, 'apply_child_entitlement_to_2026_09_30_nav': False,
         'must_reverse_post_cutoff_vendor_factor_for_historical_price_units': True,
         'evidence': [ctva, ctva_announcement]},
    ]
    for case in cases:
        case['execution_admitted'] = False
        case['factor_or_strategy_performance'] = False
    engine_paths = [HERE.parent / 'cross_market_promotion_20261104/paper_ledger.py',
        HERE.parent / 'us_factor_promotion_20261104/historical_merger_ledger.py',
        HERE.parent / 'us_factor_promotion_20261104/historical_execution.py',
        HERE.parent / 'financial_factor_expansion_20261105_v1/run.py']
    save(HERE / 'critical_cases.json', {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'cases': cases, 'code_sha256': sha(__file__), 'orders_enabled': False,
        'native_adapter_compatibility': {
            'method': 'SOURCE_INSPECTION_NOT_A_RUNTIME_REPLAY_TEST',
            'sources': {str(p): sha(p) for p in engine_paths},
            'current_scope': 'Existing native ledger supports ordinary dividends; historical adapter adds one frozen EXAS cash-merger contract.',
            'gap': 'General splits, compound distributions, stock mergers, cash-in-lieu and contingent rights require an isolated adapter before replaying the broad cohort.',
            'dividend_clock_model_already_supported': 'Financial-factor runner models issuer payment-date cash after close plus5min; this is not authenticated broker cash availability.',
            'old_paper_engine_modified': False,
        }})
    print({'critical_cases': len(cases), 'LEN_future_mark_event_change': adjusted_change,
        'HON_exact_legal_sequence_utc': [x['effective_at'] for x in cases[0]['legal_sequence']],
        'new_strategy_returns_computed': False})


if __name__ == '__main__':
    run()
