"""Apply the user's explicit risk mandate without rewriting frozen old results."""
from datetime import datetime, timezone
from pathlib import Path
from ..broad_cash_combinations_20261105_v1.register import read, save, sha

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'factor_etf_combinations_20261105_v1'
CROSS = HERE.parent / 'cross_market_promotion_20261104'


def run():
    completion = SOURCE / 'completion.json'
    original = read(completion)
    assert sha(completion) == 'bf8cb7af51e25f58a3b180227111bc6bc50c3c2e2338109623c6121747d749a1'
    assert all(sha(p) == h for p, h in original['files'].items())
    protected = read(HERE.parent / 'cash_yield_combinations_20261105_v1/protected_before.json')
    assert all(sha(p) == h for p, h in protected['files'].items())
    save(HERE / 'protected_before.json', protected)
    previous = read(SOURCE / 'protocol.json')
    evidence = [completion, SOURCE / 'protocol.json', SOURCE / 'data.json', SOURCE / 'data_admission_v2.json',
                SOURCE / 'assessment.json', SOURCE / 'benchmark_review.json',
                SOURCE / 'prospective_observation_design.json', SOURCE / 'execution/formation.json',
                SOURCE / 'execution/control_formation.json', SOURCE / 'execution/benchmark_formation.json',
                SOURCE / 'execution/clocks.json', CROSS / 'paper_ledger.py', CROSS / 'paper_store.py',
                HERE.parents[1] / 'src/tools/paper_trade/order_lifecycle.py']
    save(HERE / 'protocol.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'role': 'EXPLICIT_USER_MANDATE_REASSESSMENT_AND_NATIVE_VALIDATION_NOT_NEW_HYPOTHESIS',
        'user_choice': '收益优先：争取跑赢标普，历史最大回撤控制在35%以内（建议）',
        'user_reply_question_id': 'call_1edc766044b14e5d9dda9dbb9e941acd:0',
        'prior_authorization': 'Historical costed holdout plus execution validation before independent model-paper observation; future profit not prerequisite to start observation. No real trading authorization.',
        'history_seen': 'All23combination results already seen. Reassessment is explicitly retrospective under newly confirmed user preferences; no new OOS claim.',
        'research_mandate': {'primary': ['same-cost full-window return>SPY_monthly', 'historical maximum daily close drawdown<=0.35'],
            'validation': ['both original cost cases', 'original2023-2026Sep historical holdout return>same-costSPY_monthly'],
            'report_not_additional_veto': ['all calendar years and3originalblocks', 'QQQ and single-factor opportunity costs',
                'paired-bootstrap uncertainty', 'idealized gross benchmark reference', 'combination contribution and actual gross'],
            'paper_interpretation': 'A model-paper candidate may pass this economic mandate without proven statistical alpha or beating every component. Disclose weaker alternatives/tradeoffs. Historical35percent does not guarantee future loss bound.'},
        'candidate_rules_unchanged': previous['candidates'], 'window': previous['account_window'],
        'capital': previous['capital'], 'costs': previous['costs'],
        'native_validation_accounts': ['quality_momentum', 'SPY_monthly', 'QQQ_monthly', 'QUAL_monthly', 'MTUM_monthly'],
        'native_validation': 'Independently regenerate prior-close targets and next-open cash/volume-constrained fills through unchanged native Ledger/OrderBook; compare all daily cash, positions, receivables, NAV, order requests and fills with frozen isolated accounts in both costs. Test transaction rollback, duplicate-event idempotence, historical settlement clocks and disk restart.',
        'fill_allocation': 'Preserve the original ETF account: sells then buys, each symbol alphabetical; whole shares; prior-session0.1percent volume cap; zero current volume prevents fills; max feasible quantity from settled cash; DAYexpiry. This dedicated cohort is not the older proportional allocator account.',
        'settlement_and_dividend_timing': previous['execution'] + ' Payment-date close cash remains a declared issuer-date model; no broker receipt claim.',
        'separation': 'Existing seven paper accounts, their engine sources and real-order switches remain unchanged. New cohort only after validation; same native core loaded without editing.',
        'new_strategy_hypotheses': 0, 'quarterly_inputs_retained_for_later_research': True,
        'sources': {str(p): sha(p) for p in evidence}, 'registration_code_sha256': sha(__file__),
        'orders_enabled': False, 'paper_accounts_created': False, 'production_eligible': False})
    results = []
    for name in previous['candidates']:
        for cost in previous['costs']:
            a = read(SOURCE / 'execution' / (cost + '__' + name) / 'summary.json')
            b = read(SOURCE / 'execution' / (cost + '__SPY_monthly') / 'summary.json')
            checks = {'full_return_beats_same_cost_SPY': a['return'] > b['return'],
                'maximum_drawdown_within35percent': a['max_close_drawdown'] <= .35,
                'original_historical_holdout_excess_positive': a['block_returns']['2023_2026Sep'] > b['block_returns']['2023_2026Sep']}
            results.append({'candidate': name, 'cost': cost, 'checks': checks, 'pass': all(checks.values()),
                'candidate_summary': a, 'SPY_summary': b,
                'source_sha256': sha(SOURCE / 'execution' / (cost + '__' + name) / 'summary.json')})
    admitted_to_validation = [name for name in previous['candidates'] if all(r['pass'] for r in results if r['candidate'] == name)]
    save(HERE / 'mandate_review.json', {'reviewed_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'HISTORICAL_USER_MANDATE_REVIEW_NOT_PAPER_ADMISSION',
        'candidates_passing_historical_mandate': admitted_to_validation,
        'comparisons': results, 'old_balanced_and_statistical_results_preserved': True,
        'user_mandate_confirmed': True, 'new_strategy_count': 0, 'orders_enabled': False,
        'candidate_is_best_or_alpha_proven': False, 'protocol_sha256': sha(HERE / 'protocol.json')})
    print({'historical_mandate_pass': admitted_to_validation, 'old_candidate_rules_changed': False,
           'protocol_sha256': sha(HERE / 'protocol.json')})


if __name__ == '__main__': run()
