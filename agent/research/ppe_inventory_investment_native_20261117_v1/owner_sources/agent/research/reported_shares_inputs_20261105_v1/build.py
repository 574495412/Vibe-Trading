"""Freeze and build reported-share and operating-cash-yield input diagnostics."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import numpy as np
import pandas as pd
from ..broad_cash_combinations_20261105_v1.register import read, save, sha
from ..broad_universe_source_audit_20261105_v1.financial_coverage import metadata_rows
from ..broad_trend_combinations_20261105_v1.formation import price_panels
from .shares import select, roll_forward

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'broad_universe_source_audit_20261105_v1'
PREVIOUS = HERE.parent / 'trend_structure_combinations_20261105_v1'


def register():
    old = read(PREVIOUS / 'protocol.json')
    paths = [PREVIOUS / name for name in ['protocol.json', 'formation/decisions.json', 'screen_completion.json']]
    paths += [SOURCE / 'audit_checkpoint.json', SOURCE / 'anchor_security_links_v2.json',
              HERE.parent / 'broad_price_units_20261105_v1/checkpoint.json',
              HERE.parent / 'broad_factor_inputs_20261105_v1/input_completion.json', HERE / 'references/receipts.json']
    save(HERE / 'protocol.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'stage': 'FROZEN_INPUT_DIAGNOSTIC_BEFORE_NEW_VALUATION_FEATURES_OR_PORTFOLIO_RESULTS',
        'history_seen': 'Prior21 combination results and initial aggregate DEI coverage467of498 issuers have been seen. No new yield-factor returns or selections have been computed.',
        'question': 'Can original reported point shares and a causal nominal quote support operating-cash-flow yield and capitalization diagnostics?',
        'issuer_members': old['issuer_members'], 'issuer_sectors': old['issuer_sectors'],
        'unlinked_labels_retained': old['unlinked_labels_retained'], 'historical_issuers': 500,
        'forms': sorted(__import__(__package__ + '.shares', fromlist=['FORMS']).FORMS),
        'share_selection': 'Latest reportDate, then acceptance+1h, then accession; including amendments. Require DEI entitywide point shares from that accession. No fallback to old reports, GAAP counts, weighted-average shares or public float.',
        'share_freshness_days_since_observation': 183,
        'share_date': 'ReportDate<=cover observation date<=filingDate; positive finite integer shares. Equal duplicates collapse; conflicting latest point values are unknown.',
        'share_roll_forward': 'Only effective integer-forward split model events strictly after observation and by decision date. Any action on observation date, or nonsimple event since observation, is unknown. Later buybacks/issuance unknown; this is a reported-share proxy, not current exact market equity.',
        'multi_class': 'Multiple historical listed classes remain unknown; do not multiply total shares by one selected class price. Entitywide DEI can also be absent for unlisted classes.',
        'quote': 'Existing nominal_candidate_close at formation, finite positive and positive volume. No adj_close, no return target labels.',
        'lifecycle': 'Reuse verified financial issuer-state terminal/successor exclusion; retain all500 original issuers including unknowns.',
        'formulas': {'market_value_proxy': 'split-rolled last reported DEI shares * contemporaneous nominal close',
                     'OCFY': 'same-accession annual operating cash flow / market_value_proxy',
                     'FCFY': '(same-accession annual operating cash flow - reported cash PPandE capex) / market_value_proxy'},
        'financial_rules': 'Reuse annual acceptance+1h,550day freshness,330-400day same-accession USD fiscal window; capex must be nonnegative. Keep signed yields. No accrual-based CFO fallback.',
        'source_adaptation': 'OpenSourceAP cfp direct-oancf branch inspires OCFY; issuer denominator here is a disclosed stale-share proxy, not CRSP contemporaneous permco market equity. CF uses income+depreciation; BM uses tangible book equity and fiscal-year-end value: neither is implemented under those names.',
        'diagnostics': 'Per-date coverage/reasons/sector missingness, share age, concentration among known proxy values, normalized sector-rank dependence of OCFY/FCFY/Q/C/M12 on common known inputs. Minimum10 per fixed2022 sector. No return labels, alpha, portfolios or promotion.',
        'original_cover_check': 'Parse retained anchor annual covers and compare entitywide DEI facts at matching accession/date to current companyfacts; preserve dimensioned facts as coverage evidence, not summed issuer shares.',
        'sources': {str(p): sha(p) for p in paths},
        'code': {str(HERE / n): sha(HERE / n) for n in ['build.py', 'shares.py', 'test_shares.py']},
        'strategy_candidates_registered': 0, 'new_portfolio_returns_computed': False,
        'orders_enabled': False, 'production_eligible': False})


def filings(folder, sources):
    path = folder / 'submissions.json'; receipt = read(path.with_name(path.name + '.receipt.json'))
    assert receipt['status'] == 'CAPTURED' and sha(path) == receipt['sha256']
    sources[str(path)] = receipt['sha256']; sub = read(path)
    rows = metadata_rows(sub['filings']['recent'])
    for item in sub['filings'].get('files', []):
        if item['filingTo'] >= '2020-01-01' and item['filingFrom'] <= '2026-09-30':
            path = folder / item['name']; receipt = read(path.with_name(path.name + '.receipt.json'))
            assert receipt['status'] == 'CAPTURED' and sha(path) == receipt['sha256']
            sources[str(path)] = receipt['sha256']; rows.extend(metadata_rows(read(path)))
    unique = {}
    for row in rows:
        acc = row['accessionNumber']
        assert acc not in unique or unique[acc] == row
        unique[acc] = row
    return list(unique.values())


def run():
    p = read(HERE / 'protocol.json')
    for path, h in (p['sources'] | p['code']).items():
        assert sha(path) == h, path
    previous = read(PREVIOUS / 'formation/decisions.json')
    close, volume, _, _, events = price_panels()
    save(HERE / 'price_events.json', events)
    output = {d: {} for d in previous}; sources = {}; counts = Counter(); raw_profile = []
    for cik, symbols in p['issuer_members'].items():
        folder = SOURCE / 'sec_raw' / cik; all_filings = filings(folder, sources)
        path = folder / 'companyfacts.json'; receipt = read(path.with_name(path.name + '.receipt.json'))
        assert receipt['status'] == 'CAPTURED' and sha(path) == receipt['sha256']
        sources[str(path)] = receipt['sha256']
        facts = read(path)['facts'].get('dei', {}).get('EntityCommonStockSharesOutstanding', {}).get('units', {}).get('shares', [])
        annual_path = SOURCE / 'financial_coverage' / (cik + '.json')
        annuals = read(annual_path); sources[str(annual_path)] = sha(annual_path)
        raw_profile.append({'cik': cik, 'symbols': symbols, 'all_DEI_rows': len(facts),
            'rows_filed_2021_through_cutoff': sum('2021-01-01' <= r.get('filed', '') <= '2026-09-30' for r in facts)})
        for day, old in previous.items():
            asof = datetime.fromisoformat(old['asof']); prior = old['issuer_states'][cik]
            share = select(all_filings, facts, asof, p['share_freshness_days_since_observation'])
            rolled = roll_forward(share, day, symbols[0], events) if len(symbols) == 1 else {'status': 'UNKNOWN', 'reason': 'multiple_listed_classes'}
            reason = prior['lifecycle_exclusion'] or (rolled.get('reason') if rolled['status'] == 'UNKNOWN' else None)
            price, market = None, None
            if reason is None:
                raw = close.loc[pd.Timestamp(day), symbols[0]]; vol = volume.loc[pd.Timestamp(day), symbols[0]]
                if not np.isfinite(raw) or raw <= 0 or not np.isfinite(vol) or vol <= 0:
                    reason = 'missing_or_untradeable_nominal_quote'
                else:
                    price = str(raw); market = Decimal(rolled['value']) * Decimal(price)
            annual_state = annuals['states'][day]
            annual = annuals['annual_records'].get(annual_state.get('accession'))
            numerators, yields = {}, dict.fromkeys(['OCFY', 'FCFY'])
            if annual and annual_state['status'] != 'UNKNOWN' and not annual['annual_start_conflict']:
                fields = annual['fields']
                for k in ['cfo', 'capex']:
                    f = fields.get(k, {})
                    if (f.get('status') == 'AVAILABLE' and f.get('unit') == 'USD'
                            and f.get('end') == annual['period_end'] and f.get('start') == annual['annual_start']
                            and all(r.get('accn') == annual['accession'] for r in f['source_rows'])):
                        numerators[k] = f['value']
            if market is not None and 'cfo' in numerators:
                yields['OCFY'] = str(Decimal(numerators['cfo']) / market)
                if 'capex' in numerators and Decimal(numerators['capex']) >= 0:
                    yields['FCFY'] = str((Decimal(numerators['cfo']) - Decimal(numerators['capex'])) / market)
            row = {'symbols': symbols, 'sector': p['issuer_sectors'][cik], 'asof': old['asof'],
                'reported_shares': share, 'rolled_shares': rolled, 'market_proxy_unknown_reason': reason,
                'nominal_quote': price, 'market_value_proxy': str(market) if market is not None else None,
                'annual_accession': annual_state.get('accession'), 'annual_numerators': numerators,
                'values': yields, 'lifecycle_exclusion': prior['lifecycle_exclusion'],
                'tradeability_and_exact_market_equity_verified': False}
            output[day][cik] = row
            counts['issuer_states'] += 1; counts['reported_shares_available'] += share['status'] == 'AVAILABLE_REPORTED_SHARES'
            counts['market_proxy_available'] += market is not None
            for k, v in yields.items(): counts[k] += v is not None
        if len(raw_profile) % 100 == 0: print({'issuer_inputs_processed': len(raw_profile)}, flush=True)
    for day, old in previous.items():
        for symbol in p['unlinked_labels_retained']:
            output[day]['UNLINKED:' + symbol] = {'symbols': [symbol], 'sector': None, 'asof': old['asof'],
                'reported_shares': {'status': 'UNKNOWN', 'reason': 'unlinked_issuer'},
                'market_proxy_unknown_reason': 'unlinked_issuer', 'market_value_proxy': None,
                'values': dict.fromkeys(['OCFY', 'FCFY'])}
    save(HERE / 'features.json', output)
    save(HERE / 'input_manifest.json', {'sources': sources, 'protocol_sha256': sha(HERE / 'protocol.json'),
        'features_sha256': sha(HERE / 'features.json'), 'price_events_sha256': sha(HERE / 'price_events.json'),
        'counts': dict(counts), 'issuer_decision_denominator': 500 * len(previous), 'raw_DEI_profile': raw_profile,
        'new_portfolio_returns_computed': False, 'orders_enabled': False})
    print(dict(counts))


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['register']: register()
    elif sys.argv[1:] == ['run']: run()
    else: raise SystemExit('Use register, then run.')
