"""Pre-return screening amendment following the user's materiality instruction."""
from datetime import datetime, timezone
from .register import HERE, read, save, sha


def run():
    sources = [HERE / x for x in ['protocol.json', 'formation_v2/decisions.json',
        'formation_v2/independent_verification.json', 'dividend_inputs.json',
        'execution_requirements.json', 'stockanalysis_web/mktx_supplement.json']]
    sources += [HERE.parent / 'broad_price_units_20261105_v1' / x for x in
        ['nominal_price_candidates.parquet', 'release_subset.parquet', 'action_leads.json', 'normalization_plan.json']]
    sources += [HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json',
        HERE.parent / 'factor_etf_combinations_20261105_v1/data.json',
        HERE.parent / 'cross_market_promotion_20261104/validation_accounts.py',
        HERE.parent / 'us_factor_promotion_20261104/historical_execution.py']
    save(HERE / 'screen_policy.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'user_instruction': '这种小点不用考虑吧',
        'interpretation': 'Do not delay first economic screening for negligible arithmetic, fractional cash or exact broker recording details. Preserve material price units, distributions, chronology and costs.',
        'hypotheses_targets_or_selection_changed': False,
        'role': 'FIRST_COSTED_RESEARCH_SCREEN_NOT_NATIVE_EXECUTION_OR_PAPER_ADMISSION',
        'screen_all_frozen_portfolios_once': True,
        'account': 'USD100000, whole shares, previous-close target quantities, next-open execution,30/10bp and60/20bp costs,minimum fee1,proportional settled-cash buy allocation,0.1% previous-volume cap,native modeled T+2/T+1 sale settlement.',
        'dividends': 'Published ex-date entitlement,30% withholding, publisher pay-date or next session close+5min. Nasdaq published nominal amounts; StockAnalysis split-adjusted amounts restored with disclosed integer forward split leads. Current-vintage source estimates remain labeled.',
        'small_conflict': 'MKTX2024-08-12 package-only0.74 is not double-counted: both Nasdaq and StockAnalysis identify2024-08-21. Report maximum direct dollar impact under actual holdings as a sensitivity, not a reason to stop.',
        'corporate_actions': 'Integer forward splits are modeled from publisher leads and bound original announcements where relevant. Noninteger factors are never share ratios. Known holding-company1:1 continuity and ticker changes preserve held shares. Other material actions stop that account with explicit incomplete status until supported; never drop the security.',
        'screening_approximations': ['Source price units remain the already declared provider-history reconstruction.',
            'Public dividend histories are retrospective, not authenticated broker receipts.',
            'No claim of native engine parity until separately checked.',
            'Minor direct sensitivity is reported in USD and basis points; it cannot establish an overall bound on path-dependent reinvestment.'],
        'decision_rule': 'A fully evaluated screen candidate must first meet the unchanged SPY,holdout,drawdown and component conditions before expensive native execution work. Failed and incomplete accounts are retained.',
        'no_new_economic_returns_viewed': True, 'sources': {str(p): sha(p) for p in sources},
        'orders_enabled': False, 'production_eligible': False})
    print({'screen_policy_sha256': sha(HERE / 'screen_policy.json'), 'strategy_parameters_changed': False})


if __name__ == '__main__':
    run()
