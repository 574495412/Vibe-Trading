"""Fix screening approximations before the first economic run."""
import copy
from datetime import datetime, timezone
from .register import HERE, read, save, sha


def run():
    dividends = copy.deepcopy(read(HERE / 'dividend_inputs_v2.json'))
    dividends['symbols']['ATVI']['rows'].append({
        'ex_date': '2023-08-01', 'pay_date': '2023-08-17', 'amount': '0.99',
        'source': 'Issuer July19 announcement recordAug2/payAug17; package exAug1 consistent with T+2 and Vienna exchange bulletin',
        'source_path': str(HERE / 'ATVI_AMCR_primary_web.json'),
        'source_sha256': sha(HERE / 'ATVI_AMCR_primary_web.json')})
    unresolved = []
    differences = []
    for g in dividends['differences']:
        if g['symbol'] == 'ATVI' and g['date'] == '2023-08-01':
            continue
        if g['issue'] == 'PACKAGE_EVENT_MISSING_PUBLISHER_PAYMENT' and g['symbol'] in ['JNPR', 'PEAK']:
            row = {'ex_date': g['date'], 'pay_date': None, 'amount': str(g['package_amount']),
                'source': 'Pinned package nominal cash; payment clock UNKNOWN; nonspendable after-tax receivable for first screen only',
                'payment_clock_unknown': True}
            dividends['symbols'][g['symbol']]['rows'].append(row)
            unresolved.append({'symbol': g['symbol'], **row})
            continue
        differences.append(g)
    dividends.update(differences=differences, unresolved_payment_rows=unresolved,
        screen_preparation_code_sha256=sha(__file__), input_sha256=sha(HERE / 'dividend_inputs_v2.json'))
    save(HERE / 'dividend_inputs_screen.json', dividends)
    prior = read(HERE.parent / 'broad_cash_combinations_20261105_v1/screen_policy.json')
    sources = [p for p in prior['sources'] if 'broad_cash_combinations' not in p]
    sources += [str(HERE / p) for p in ['protocol.json', 'formation/decisions.json', 'formation/verification.json',
        'execution_requirements.json', 'dividend_inputs_screen.json', 'ATVI_AMCR_primary_web.json', 'WRB_primary_web.json']]
    save(HERE / 'screen_policy.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'role': 'FIRST_COSTED_RESEARCH_SCREEN_NOT_NATIVE_EXECUTION_OR_PAPER_ADMISSION',
        'no_new_economic_returns_viewed': True, 'hypotheses_targets_or_selection_changed': False,
        'account': prior['account'], 'user_instruction': '这种小点不用考虑吧',
        'dividends': 'Published nominal amounts; 30% withholding; first session on/after pay date close+5min. JNPR/PEAK missing payment clocks remain nonspendable net receivables, separately zero-valued in a preregistered stress. No zero-filling of unknown source values.',
        'date_conflicts': 'Ignore MKTX2024-08-12 and ETN2025-11-05 package-only events; publisher histories identify Aug21 and Nov6 respectively. Report held direct cash sensitivity; never double pay.',
        'share_splits': 'Integer forward splits use existing leads. WRB2024-07-11 actual3:2 and AMCR2026-01-15 actual1:5 use issuer evidence, independently of the fixed feature exclusion rule. Whole shares rounded down; fractional residual valued at event-day opening price less proportional fees/slippage and converted to modeled cash after that close. No tax on split principal assumed. This is not the broker CIL price or timing.',
        'cash_merger': 'SEE fixed gross42.15/share replaces old common on legal/halt date; nonspendable until actual cash evidence, which is unavailable. Source was available during that session, before closing valuation. No same-open buying power or decision uses the consideration. Unknown withholding and delivery stay labeled. Zero-value stress is deliberately severe, not an estimate.',
        'unsupported_material_actions': 'Stop affected account and retain its prefix; do not discard that issuer from the strategy or stop unrelated candidates.',
        'sensitivity_cases': ['standard', 'unresolved_cash_zero'],
        'sensitivity_definition': 'Zero-value case sets only modeled fractional CIL, unknown-payment dividends and SEE cash-merger receivables to zero from entitlement. Replays the complete account path. Does not change target weights or any signal.',
        'small_conflict_bound': 'Direct dollar sensitivities for excluded package-only dates are not total reinvestment bounds.',
        'sources': {p: sha(p) for p in sources},
        'orders_enabled': False, 'production_eligible': False})
    print({'payment_clock_unknown_rows': len(unresolved), 'policy_sha256': sha(HERE / 'screen_policy.json')})


if __name__ == '__main__':
    run()
