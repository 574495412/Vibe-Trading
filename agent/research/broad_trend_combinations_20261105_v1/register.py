"""Preregister a distinct price-trend family before computing its portfolios."""
from datetime import datetime, timezone
from pathlib import Path
from ..broad_cash_combinations_20261105_v1.register import read, save, sha

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / 'broad_cash_combinations_20261105_v1'


def run():
    prior = read(PRIOR / 'protocol.json')
    protected = read(PRIOR / 'protected_before.json')
    assert all(sha(p) == d for p, d in protected['files'].items())
    save(HERE / 'protected_before.json', protected)
    sources = [PRIOR / f for f in ['protocol.json', 'formation_v2/decisions.json', 'screen_completion.json',
        'screen.py', 'audit_screen.py', 'dividend_inputs.json', 'evaluation.json']]
    sources += [HERE.parent / 'broad_price_units_20261105_v1' / f for f in
        ['nominal_price_candidates.parquet', 'normalization_plan.json', 'action_leads.json', 'release_subset.parquet']]
    sources += [HERE.parent / 'broad_factor_inputs_20261105_v1/features.json',
        HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json']
    sources += [p for p in (HERE / 'references').glob('*') if p.is_file()]
    save(HERE / 'protocol.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(), 'schema': 'broad-trend-combinations-v1',
        'objective': 'Test whether independent price-trend,quality and risk information adds combination value beyond SPY and momentum alone.',
        'history_seen': 'All previous15 combination results, including broad cash F/I and S/C failures. New price-trend portfolio returns have not been computed.',
        'independent_oos_verified': False, 'historical_security_labels': 503, 'historical_issuers': 500,
        'issuer_members': prior['issuer_members'], 'issuer_sectors': prior['issuer_sectors'],
        'unlinked_labels_retained': prior['unlinked_labels_retained'], 'window': prior['window'],
        'price_data': {'basis': 'Already sealed nominal OHLC candidates reconstructed under stated provider history. Never package adj_close.',
            'simple_splits': 'Integer forward-split lead>=2 rescales the same-day price return. Share mechanics remain a separately reported execution model.',
            'non_simple_actions': 'If a published noninteger/unknown adjustment event occurs inside the trailing252-session interval, price characteristics are unknown until the interval clears. Only events on/before the formation date can exclude; future events cannot exclude earlier observations.',
            'missing': 'Require253 consecutive scheduled sessions of finite positive nominal close and positive reported volume. No ffill,zero-return substitution or current-membership replacement.',
            'price_returns': 'g_t=P_t*simple_split_t/P_previous. No cash-dividend reinvestment in the signal. Ordinary dividends remain in account economics.',
            'known_limit': 'Current-capture historical provider and SEC versions. Input quality mask is observed-action-date based, not proof of historic database publication vintage.'},
        'factors': {'M': 'Price momentum:product(g[t-251:t-21])-1;252/21 session endpoints,231 daily returns.',
            'V': 'Negative trailing63-session sample standard deviation of price returns;ddof1.',
            'R': 'Price momentum M divided by positive trailing63-session standard deviation;no leverage implied.',
            'Q': 'Existing point-in-time conservative profitability=min(CFO,NIparent)/assets;retain original accession clocks and missing values.'},
        'share_class_aggregation': 'Arithmetic mean of each original class characteristic;all classes must be known. This is an average characteristic, not the volatility of a rebalanced class portfolio.',
        'normalization': {'common_mask': ['M', 'V', 'R', 'Q'],
            'Q': 'Within fixed2022 sector average tied rank/(n+1),at least10 common issuers.',
            'M_V_R': 'Across all common eligible issuers average tied rank/(n+1). Sector bets are permitted and must be reported.',
            'own_controls': 'M_all_known uses all price-known linked active issuers without Q mask. Q_all_known uses its own within-sector known mask and minimum10.',
            'signed_values': 'Negative momentum and profitability are known values;no positivity threshold.',
            'lifecycle': prior['normalization']['lifecycle'], 'arithmetic': 'Rational tied-rank combinations and CIK ascending tie break.'},
        'candidates': {
            'momentum_quality': {'components': {'M': '0.5', 'Q': '0.5'}, 'component_controls': ['M_only_common', 'Q_only_common'],
                'hypothesis': 'Price persistence and cash-backed profitability may jointly reject low-quality recent winners.'},
            'momentum_low_risk': {'components': {'M': '0.5', 'V': '0.5'}, 'component_controls': ['M_only_common', 'V_only_common'],
                'hypothesis': 'Rank diversification between persistence and realized risk may retain returns with fewer unstable winners.'},
            'risk_adjusted_momentum_quality': {'components': {'R': '0.5', 'Q': '0.5'}, 'component_controls': ['R_only_common', 'Q_only_common'],
                'hypothesis': 'Quality may add information to momentum per unit risk beyond either characteristic alone.'}},
        'controls': ['M_only_common', 'V_only_common', 'R_only_common', 'Q_only_common',
            'M_all_known', 'Q_all_known', 'equal_weight_common', 'SPY_full_monthly', 'SPY_matched_target_gross', 'QQQ_full_monthly'],
        'portfolio': prior['portfolio'], 'capital': prior['capital'], 'costs': prior['costs'],
        'execution': {'screen': 'Reuse the audited whole-share settled-cash screen and native buy-allocation/settlement equations;minimum fee1;previous-close target,next-open model,DAY expiry;no leverage.',
            'materiality': 'Minor rights and source rounding get fixed documented approximations and sensitivity before results;material unresolved assets remain explicit unknowns.',
            'dividends': '30% withholding,publisher payment date close+5min availability. Reuse captured data then fill new holdings requirements.',
            'no_price_or_universe_rescue': True},
        'evaluation': {'both_costs': 'Full return>SPY;daily drawdown<=SPY;positive2025+holdout excess;>=3of4 calendar blocks beatSPY.',
            'increment': 'Beat own components,M_all_known and Q_all_known on full return. Report all controls,sector mix,realized gross,concentration,costs and cash.',
            'uncertainty': 'Paired21-session block bootstrap2000 draws,seed20261105,Bonferroni3 SPY comparisons;descriptive only.',
            'paper_next': 'Only economically competitive complete historical accounts proceed to native execution validation and a separate paper observation plan/ledger.',
            'preserve_failures': 'Do not alter factors,lookbacks,weights,topK,sector or window after results.'},
        'sources': {str(p): sha(p) for p in sources}, 'registration_code_sha256': sha(__file__),
        'orders_enabled': False, 'production_eligible': False, 'existing_paper_state_changed': False})
    print({'registered_candidates': 3, 'controls': 10, 'protocol_sha256': sha(HERE / 'protocol.json')})


if __name__ == '__main__':
    run()
