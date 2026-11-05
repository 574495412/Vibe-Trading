"""Freeze a new price-position/medium-trend/cash-improvement family."""
from datetime import datetime, timezone
from pathlib import Path
from ..broad_cash_combinations_20261105_v1.register import read, save, sha

HERE = Path(__file__).resolve().parent
TREND = HERE.parent / 'broad_trend_combinations_20261105_v1'


def run():
    previous = read(TREND / 'protocol.json')
    refs = read(HERE / 'references/receipts.json')
    for source in refs['sources']:
        assert source['status'] == 200 and sha(source['file']) == source['sha256']
    protected = read(TREND / 'protected_before.json')
    assert all(sha(p) == h for p, h in protected['files'].items())
    save(HERE / 'protected_before.json', protected)
    sources = [TREND / p for p in ['protocol.json', 'formation/decisions.json', 'screen_completion.json']]
    sources += [HERE.parent / 'execution_diagnostics_20261105_v1' / p for p in ['evaluation.json', 'account_audit/verification.json', 'order_verification.json']]
    sources += [HERE.parent / 'trend_component_completion_20261105_v1' / p for p in ['evaluation.json', 'account_audit/verification.json']]
    sources += [HERE.parent / 'broad_factor_inputs_20261105_v1' / p for p in ['protocol.json', 'features.json', 'input_completion.json']]
    sources += [HERE / 'references/receipts.json']
    save(HERE / 'protocol.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(), 'stage': 'FROZEN_BEFORE_NEW_FORMATION_AND_ECONOMIC_RESULTS',
        'question': 'Can medium-horizon trend or closeness to an annual high combine with each other or improving cash generation to add net return beyond their own components and SPY?',
        'history_seen': 'All prior18 combinations, original M/R control completion, execution2x2 and broad cash C results already seen. This is adaptive research; the new historical holdout is not pristine independent OOS.',
        'mechanism': 'S reacts to a more recent persistent price move than M12; H measures position relative to the trailing price peak rather than endpoint growth; C measures annual cash-generation change rather than profitability level. Complementarity is a hypothesis, never inferred from their names.',
        'issuer_members': previous['issuer_members'], 'issuer_sectors': previous['issuer_sectors'],
        'historical_issuers': 500, 'historical_security_labels': 503, 'unlinked_labels_retained': previous['unlinked_labels_retained'],
        'factors': {'S': 'Price-only medium momentum:product(g[t-125:t-21])-1,126/21 session endpoints,105 daily returns;g_t=P_t*integer_split_t/P_(t-1).',
            'H': 'Current split-consistent closing price divided by maximum of last252 closing prices including current session. Not intraday-high data and not exactly12 calendar months.',
            'C': '(CFO_t-CFO_t_1)/Assets_t, existing same-accession point-in-time annual cash-flow improvement; no changed financial definition.',
            'M12_control': 'Original252/21 price-only momentum formula under the explicitly reported masks.'},
        'price_mask': '253 consecutive scheduled positive finite closes and positive volumes; integer forward splits only; any noninteger/unknown structural event in prior252 sessions makes price features unknown. No positive-volatility filter is required for S/H/M12:flat prices can be valid. No zero-filled missing prices or adj_close.',
        'normalization': {'common_mask': ['S', 'H', 'C'], 'S_H_M12': 'Global issuer percentile rank/(n+1)',
            'C': 'Within fixed2022 sector percentile rank/(n+1),minimum10 common issuers',
            'share_classes': 'Mean of all original class price characteristics;every class must be known',
            'signed': 'Signed cash changes and negative momentum remain known;no positivity screen',
            'ties': 'Exact rational tied ranks,CIK ascending', 'lifecycle': previous['normalization']['lifecycle']},
        'candidates': {
            'medium_trend_high_position': {'components': {'S': '0.5', 'H': '0.5'}, 'component_controls': ['S_only_common', 'H_only_common']},
            'medium_trend_cash_improvement': {'components': {'S': '0.5', 'C': '0.5'}, 'component_controls': ['S_only_common', 'C_only_common']},
            'high_position_cash_improvement': {'components': {'H': '0.5', 'C': '0.5'}, 'component_controls': ['H_only_common', 'C_only_common']}},
        'controls': ['S_only_common', 'H_only_common', 'C_only_common', 'M12_only_common',
            'S_all_price_known', 'H_all_price_known', 'M12_all_price_known', 'C_all_financial_known',
            'equal_weight_common', 'SPY_full_monthly', 'SPY_matched_target_gross', 'QQQ_full_monthly'],
        'portfolio': previous['portfolio'], 'capital': previous['capital'], 'costs': previous['costs'],
        'execution': 'Original DAY,next-open,whole-share,settled-cash account;normal30/10bp,double60/20bp,minimum1. New completion-order diagnostic is not silently substituted. Use audited action adapters and explicitly registered screening approximations;old paper engines untouched.',
        'window': {'anchor': '2022-12-30', 'first_trade': '2023-01-03', 'last_mark': '2026-09-30', 'historical_holdout_start': '2025-01-01'},
        'evaluation': {'economic_screen_both_costs': 'Full return>SPY;daily drawdown<=SPY;positive2025+holdout excess;>=3of4 calendar blocks beatSPY.',
            'combination_increment': 'Full return exceeds own components,M12_only_common,M12_all_price_known and relevant own-maskS/H/C controls. No unknown control can be passed.',
            'diagnostics': 'Coverage,pairwise rank dependence,sector exposure,realized gross,cash,concentration,costs,calendar periods and21-session2000-draw block bootstrap,seed20261105,Bonferroni3.',
            'materiality': 'Minor rounding or payment-clock gaps get documented fixed approximations/sensitivity;only competitive complete accounts proceed to expensive native validation and a separate paper plan.',
            'preserve_failures': 'No post-result retuning of horizons,weights,topK,window,universe or direction.'},
        'source_adaptation': 'OpenSourceAP GPL2 source read only. Mom6m monthly5lag total-return implementation becomes105 dailyprice returns skipping21days;High52 calendar-monthdailyclosingpeak becomes252sessionclosingpeak. MomRev studied but not implemented or included in candidate search.',
        'sources': {str(p): sha(p) for p in sources}, 'registration_code_sha256': sha(__file__),
        'orders_enabled': False, 'production_eligible': False})
    print({'registered_candidates': 3, 'controls': 12, 'protocol_sha256': sha(HERE / 'protocol.json')})


if __name__ == '__main__':
    run()
