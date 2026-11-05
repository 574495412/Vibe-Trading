"""Freeze two valuation mechanisms before their targets or returns are computed."""
from datetime import datetime, timezone
from pathlib import Path
from ..broad_cash_combinations_20261105_v1.register import read, save, sha

HERE = Path(__file__).resolve().parent
INPUTS = HERE.parent / 'reported_shares_inputs_20261105_v1'
PREVIOUS = HERE.parent / 'trend_structure_combinations_20261105_v1'


def run():
    previous = read(PREVIOUS / 'protocol.json')
    assert read(INPUTS / 'verification.json')['status'].startswith('PASS')
    completion = read(INPUTS / 'input_completion.json')
    assert all(sha(p) == h for p, h in completion['files'].items())
    protected = read(PREVIOUS / 'protected_before.json')
    assert all(sha(p) == h for p, h in protected['files'].items())
    save(HERE / 'protected_before.json', protected)
    finding = read(INPUTS / 'material_quality_findings.json')['findings'][0]
    sources = [INPUTS / p for p in ['input_completion.json', 'features.json', 'verification.json', 'diagnostics.json', 'material_quality_findings.json']]
    sources += [PREVIOUS / p for p in ['screen_completion.json', 'formation/decisions.json', 'screen_policy.json', 'dividend_inputs.json']]
    sources += [HERE.parent / 'broad_factor_inputs_20261105_v1/features.json']
    candidates = {
        'cash_yield_quality_blend': {
            'mechanism': 'Price paid for annual operating cash flow combined with profitability quality may distinguish profitable but expensive firms from cheap but weak firms.',
            'rule': 'Equal average of frozen within-sector OCFY and Q rank scores; top50 issuer slots.',
            'component_controls': ['OCFY_only_common', 'Q_only_common'],
            'own_mask_controls': ['OCFY_all_known', 'Q_all_known']},
        'cash_yield_trend_confirmation': {
            'mechanism': 'Require positive medium-long price persistence before buying high operating-cash yield; test whether price confirmation reduces a stale-earnings value trap.',
            'rule': 'On the same OCFY/Q/M12 common mask, keep strictly M12>0, then select top50 by within-sector OCFY ranks computed on the full common mask. No reranking after the trend gate. Unfilled issuer slots stay cash.',
            'component_controls': ['OCFY_only_common', 'M12_only_common', 'M12_positive_common'],
            'own_mask_controls': ['OCFY_all_known', 'M12_all_known']}}
    controls = ['OCFY_only_common', 'Q_only_common', 'M12_only_common', 'Q_positive_trend_common',
                'M12_positive_common', 'OCFY_all_known', 'Q_all_known', 'M12_all_known',
                'equal_weight_common', 'market_proxy_weight_common', 'SPY_full_monthly',
                'SPY_gross_cash_yield_quality_blend', 'SPY_gross_cash_yield_trend_confirmation', 'QQQ_full_monthly']
    save(HERE / 'protocol.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'stage': 'FROZEN_BEFORE_NEW_TARGETS_AND_ECONOMIC_RESULTS',
        'history_seen': 'Prior21combination results and reported-share/yield input coverage and rank diagnostics have been seen. No current candidate target lists or account returns have been computed. This is adaptive historical research.',
        'question': 'Can operating-cash-flow valuation combined with quality or positive price trend improve net performance versus SPY and its components?',
        'issuer_members': previous['issuer_members'], 'issuer_sectors': previous['issuer_sectors'],
        'unlinked_labels_retained': previous['unlinked_labels_retained'],
        'historical_issuers': 500, 'historical_security_labels': 503,
        'inputs': {'OCFY': 'Frozen annualCFO / reported-share market-value proxy. Signed values retained; no zero capex or weighted-average-share substitute.',
                   'Q': 'Existing min(CFO,parentNI)/assets with original annual disclosure clocks.',
                   'M12': 'Existing split-consistent252/21 price-only momentum; same complete-positive-price-volume and structural-break rules.'},
        'normalization': {'common_mask': ['OCFY', 'Q', 'M12'],
            'OCFY_Q': 'Within fixed2022 sector average tied percentile rank/(n+1),minimum10 common issuers.',
            'M12': 'Global average tied percentile rank/(n+1) on the same final common mask.',
            'own_masks': 'OCFY/Q use their respective available eligible issuer-sector sets withminimum10; M12 global eligible own-price mask.',
            'ties': 'Exact rational ranks; CIK ascending for equal portfolio scores.'},
        'candidates': candidates, 'controls': controls,
        'portfolio': previous['portfolio'], 'capital': previous['capital'], 'costs': previous['costs'],
        'market_proxy_weight_control': 'Weight the same common issuer set proportional to its known reported-share market-value proxy, split across original classes; max gross1. No per-name cap. This is a fixed-cohort incomplete-class proxy, not S&P500 replication.',
        'known_new_buy_restrictions': [{'symbol': 'SIVB', 'effective_date': finding['evidence']['halt_date'],
            'research_available_at': finding['evidence']['source']['research_available_at'],
            'source': finding['evidence']['source'],
            'rule': 'Exclude new targets only once both restriction effective date and source availability are past. Retain prior history and holdings; do not assume OTC order routing.'}],
        'lifecycle': 'Reuse current independently checked old-common/successor financial exclusions. Additional unknown material events stop affected account with retained prefix; no candidate-specific post-result universe edits.',
        'execution': previous['execution'], 'window': previous['window'],
        'costed_screen_policy': {
            'candidate_cost_cases': ['normal', 'double'], 'assumption_cases': ['standard', 'unresolved_cash_zero'],
            'reference_policy': str(PREVIOUS / 'screen_policy.json'),
            'held_SIVB_halt': 'If held when its actual March10Nasdaq halt/missing tradable quote occurs, stop as incomplete unless an explicit causal marking/recovery adapter is frozen before new economic results. Do not silently liquidate using OTC quotes or anticipate the later common cancellation.',
            'new_action_adapters': 'May repair source-grounded data/execution omissions without changing candidate rules; preserve first attempts and freeze implementation before rerun.',
            'minor_gaps': 'Use declared fixed approximations and sensitivity; do not block first economic screen on immaterial cents or exact unverified cash arrival.'},
        'evaluation': {
            'new_family_policy': 'Prospective return-first research screen, chosen under the earlier user instruction to relax standards. Does not relabel any of the21previous failures.',
            'required_both_costs': ['full_window_total_return>SPY_full_monthly',
                'full_window_total_return>candidate_specific_SPY_target_gross_control',
                '2025plus_historical_holdout_return>SPY_full_monthly', 'max_daily_drawdown<=0.35'],
            'combination_increment': 'Reject if any required own-component or own-mask control weakly dominates the candidate in both full-window net return and max drawdown with at least one strict advantage. Otherwise report tradeoff, not automatic alpha. Unknown required controls prevent a pass.',
            'additional_control_reporting': ['Q_positive_trend_common', 'equal_weight_common', 'market_proxy_weight_common', 'QQQ_full_monthly'],
            'stability': 'Report all4calendar blocks and21session paired2000draw bootstrap seed20261105 withBonferroni2 descriptive intervals. No3of4calendar hard gate and no significance claim for the adaptive campaign.',
            'exposure': 'Report realized gross and cash. Candidate-specific target-gross SPY is not realized-exposure matching. For competitive candidates add a separately labeled causal lagged-realized-gross SPY diagnostic before native execution validation.',
            'sensitivity': 'Report zero-unresolved-claim rerun; any material assumption-dependent pass remains unresolved for promotion.',
            'paper': 'Historical costed holdout and native execution validation must pass before a separate paper plan is admitted. No new independent forward results required before opening paper observation.',
            'preserve_failures': 'No post-result retuning of directions,rank weights,zero trend gate,top50,window,cohort,costs or risk cap.'},
        'sources': {str(p): sha(p) for p in sources}, 'registration_code_sha256': sha(__file__),
        'new_portfolio_returns_computed': False, 'orders_enabled': False, 'production_eligible': False})
    print({'candidates': len(candidates), 'controls': len(controls), 'protocol_sha256': sha(HERE / 'protocol.json')})


if __name__ == '__main__': run()
