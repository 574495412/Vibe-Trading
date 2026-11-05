"""Freeze first-screen source extensions and modeled corporate-action terms."""
from datetime import datetime, timezone
import pandas as pd
from .register import HERE, TREND, read, save, sha


def run():
    old = read(TREND / 'screen_policy.json')
    am = read(TREND / 'distribution_screen_amendment.json')
    child = read(TREND / 'distribution_child_quotes.json')
    wrk = HERE.parent / 'trend_component_completion_20261105_v1'
    child['quotes']['SW'] = read(wrk / 'SW_quotes.json')['quotes']
    child['additional_SW_source'] = {'path': str(wrk / 'SW_quotes.json'), 'sha256': sha(wrk / 'SW_quotes.json')}
    save(HERE / 'distribution_child_quotes.json', child)
    am.update(current_scope='S/H/C candidate family before first economic results',
        child_quotes_sha256=sha(HERE / 'distribution_child_quotes.json'),
        new_candidate_returns_viewed=False)
    am['sources'][str(wrk / 'protocol.json')] = sha(wrk / 'protocol.json')
    save(HERE / 'distribution_screen_amendment.json', am)
    lifecycle_path = HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json'
    lifecycle = read(lifecycle_path)['events']
    selected = {s: next(e for e in lifecycle if e['symbol'] == s) for s in ['ATVI', 'HES', 'CMA', 'WRK']}
    assert selected['ATVI']['consideration']['fixed_cash_usd_per_share'] == '95.00'
    assert selected['HES']['consideration']['stock']['shares_per_old_share'] == '1.025'
    assert selected['CMA']['consideration']['stock']['shares_per_old_share'] == '1.8663'
    raw_path = HERE.parent / 'broad_price_units_20261105_v1/release_subset.parquet'
    raw = pd.read_parquet(raw_path)
    windows = []
    for s, start, end in [('CVX', '2025-07-18', '2025-07-21'), ('FITB', '2026-02-02', '2026-02-03')]:
        window = raw[(raw.ticker == s) & (raw.date >= start) & (raw.date <= end)]
        assert len(window) == 2 and window.dividends.eq(0).all() and window.stock_splits.eq(0).all()
        windows.append({'symbol': s, 'from': start, 'through': end, 'source_rows': 2,
            'package_reports_no_dividend_or_split_in_claim_holding_window': True})
    sources = [p for p in old['sources'] if 'broad_trend_combinations' not in p]
    sources += [str(HERE / p) for p in ['protocol.json', 'formation/decisions.json', 'formation/verification.json',
        'execution_requirements.json', 'dividend_inputs.json', 'distribution_child_quotes.json',
        'distribution_screen_amendment.json', 'BDX_nominal_dividend_source.json']]
    sources += [str(TREND / 'screen_policy.json'), str(wrk / 'completion.json'), str(wrk / 'protocol.json')]
    save(HERE / 'screen_policy.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'role': 'FIRST_COSTED_SCREEN_NOT_NATIVE_EXECUTION_OR_BROKER_PROOF',
        'no_new_candidate_returns_viewed': True, 'hypotheses_or_targets_changed': False,
        'account': old['account'], 'cash_dividends': old['dividends'],
        'inherited_policy': str(TREND / 'screen_policy.json'),
        'original_unknown_payment_receivables_preserved': 'JNPR/PEAK net ordinary dividends remain nonspendable until known payment. No false zero source values.',
        'BDX_nominal_cash': 'Use captured nominal publisher0.91/0.95/1.04/1.05 amounts. Issuer2023announcement and SEC filings confirm0.91; package earlier amounts are adjusted and not legal cash per old share. No data value was tuned to returns.',
        'fixed_cash_mergers': 'Existing SEE42.15/JNPR40 model extended to ATVI95:fixed gross nonspendable receivable from legal/halt session;no invented actual pay date.',
        'stock_mergers': 'HES1.025CVX and CMA1.8663FITB replace old common at first effective regular session;mark child shares at close,model disposal following opening with declared costs and native sale settlement. Include fractional share cash-equivalent. Child claims are additional to any directly held child shares. Assumed delivery by that next open is not broker-confirmed.',
        'WRK': 'Reuse sealed completion:WRK closes July5 before17:00NY effective sequence,convert July8 into1SW plus5 gross nonspendable cash;modeled SW disposal July9. No pre-mergerSW substitution.',
        'child_windows': windows, 'source_bound_merger_records': selected,
        'other_material_actions': 'Retain incomplete account prefix on unsupported material event. Do not remove that issuer from targets.',
        'small_date_conflicts': old['date_conflicts'],
        'sensitivity_cases': ['standard', 'unresolved_cash_zero'],
        'sensitivity': 'Same whole-account zero-unresolved-assets stress as prior screen, extended to new merger stock/cash claims. Not a mathematical bound on all delivery/tax/reinvestment paths.',
        'sources': {p: sha(p) for p in sources}, 'orders_enabled': False, 'production_eligible': False})
    print({'policy_sha256': sha(HERE / 'screen_policy.json'), 'new_stock_mergers': 2, 'new_fixed_cash_merger': 1})


if __name__ == '__main__':
    run()
