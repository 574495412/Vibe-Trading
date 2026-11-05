"""Register execution diagnostics; never count them as new factor discoveries."""
from datetime import datetime, timezone
from pathlib import Path
from ..broad_cash_combinations_20261105_v1.register import read, save, sha

HERE = Path(__file__).resolve().parent
TREND = HERE.parent / 'broad_trend_combinations_20261105_v1'


def run():
    previous = read(TREND / 'screen_completion.json')
    assert sha(TREND / 'screen_completion.json') == '0b25345fbd7dc5be2124655b8c3d62012e4fd3a0d5b5efa5d5adb27c684fa848'
    assert all(sha(p) == h for p, h in previous['files'].items())
    save(HERE / 'protected_before.json', read(TREND / 'protected_before.json'))
    sources = [TREND / p for p in ['protocol.json', 'formation/decisions.json', 'screen_completion.json',
        'screen_policy.json', 'screen_spinoff_v2.py', 'evaluation.json', 'distribution_screen_amendment.json']]
    sources += [HERE / 'broker_and_settlement_reference.json', HERE / 'ibkr_fee_reference.json']
    save(HERE / 'protocol.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(), 'stage': 'POST_RESULT_EXECUTION_DIAGNOSTIC',
        'question': 'How much of the frozen trend portfolios lag comes from research trading costs and uncompleted monthly buys after sales settle?',
        'history_seen': 'All three original trend combinations failed both original cost screens. No new diagnostic account returns viewed.',
        'portfolios': ['momentum_quality', 'risk_adjusted_momentum_quality', 'momentum_low_risk', 'SPY_full_monthly', 'QQQ_full_monthly'],
        'execution_modes': ['day', 'settlement_completion'],
        'costs': {'normal': {'fee_bps': '30', 'slippage_bps': '10', 'minimum_fee': '1'},
                  'zero': {'fee_bps': '0', 'slippage_bps': '0', 'minimum_fee': '0'}},
        'zero_cost_role': 'Diagnostic removing trading costs only. Dividend withholding30% and all other capital/source assumptions retained. Not an achievable fee quote, not a mathematical upper bound on all portfolio paths.',
        'completion_rule': 'First next-open execution is unchanged. Remaining original BUY quantities get exactly one completion attempt at the first regular opening strictly after all same-day sale proceeds settle. With no sales, retry next opening. Use only then-settled cash, current opening prices, and original quantities adjusted for intervening real splits. No new scores or target recalculation. Remaining retry orders expire. Sells are never retried.',
        'cash': 'No borrowing or early use of unsettled proceeds. Existing modeled historical T+2/T+1 settlement clocks retained.',
        'security_events': 'Unchanged sealed trend source inputs and standard distribution/receivable approximation. Unknown material events stop an account.',
        'comparisons': 'Same execution/cost SPY and QQQ; paired changes in return, daily drawdown, holdout, gross, cash, turnover and fees. Cost effect and completion effect may interact; report a 2x2 table, not an additive causal claim.',
        'fees_reference_limit': 'Current IBKR public fixed US pricing is context only, not historical2023-2026 or user-specific execution proof. Original30bp model is not asserted to be an IBKR charge. No calibrated broker-fee rerun in this diagnostic.',
        'source_and_rule_changes': False, 'candidate_discovery_count_increment': 0,
        'paper_eligibility_from_this_diagnostic': False, 'orders_enabled': False,
        'sources': {str(p): sha(p) for p in sources}, 'registration_code_sha256': sha(__file__)})
    print({'diagnostic_accounts': 20, 'protocol_sha256': sha(HERE / 'protocol.json')})


if __name__ == '__main__':
    run()
