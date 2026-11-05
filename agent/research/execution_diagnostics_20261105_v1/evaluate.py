"""Report the registered 2x2 comparison without reclassifying failed signals."""
from datetime import datetime, timezone
from .register import HERE, read, save, sha


def run():
    assert read(HERE / 'account_audit/verification.json')['status'].startswith('PASS')
    assert read(HERE / 'order_verification.json')['status'].startswith('PASS')
    source = read(HERE / 'runs/summary.json')['accounts']
    lookup = {(r['strategy'], r['execution_mode'], r['cost']): r for r in source}
    comparisons, effects = [], []
    for row in source:
        assert row['full_window']
        benchmark = lookup['SPY_full_monthly', row['execution_mode'], row['cost']]
        comparisons.append({**row, 'same_contract_SPY_return': benchmark['metrics']['total_return'],
            'SPY_gap_percentage_points': 100 * (row['metrics']['total_return'] - benchmark['metrics']['total_return'])})
    for name in read(HERE / 'protocol.json')['portfolios']:
        r = {(m, c): lookup[name, m, c]['metrics'] for m in ['day', 'settlement_completion'] for c in ['normal', 'zero']}
        metric = lambda m, c: r[m, c]['total_return'] * 100
        effects.append({'strategy': name,
            'remove_costs_at_day_execution_pp': metric('day', 'zero') - metric('day', 'normal'),
            'complete_orders_at_normal_cost_pp': metric('settlement_completion', 'normal') - metric('day', 'normal'),
            'complete_orders_at_zero_cost_pp': metric('settlement_completion', 'zero') - metric('day', 'zero'),
            'interaction_pp': metric('settlement_completion', 'zero') - metric('day', 'zero') - metric('settlement_completion', 'normal') + metric('day', 'normal'),
            'zero_cost_completion_SPY_gap_pp': metric('settlement_completion', 'zero') - 100 * lookup['SPY_full_monthly', 'settlement_completion', 'zero']['metrics']['total_return']})
    failed = [r for r in comparisons if r['strategy'] not in ['SPY_full_monthly', 'QQQ_full_monthly']]
    assert all(r['SPY_gap_percentage_points'] < 0 for r in failed)
    save(HERE / 'evaluation.json', {'status': 'ALL_THREE_FROZEN_PORTFOLIOS_LAG_SPY_IN_ALL_FOUR_DIAGNOSTICS',
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'protocol_sha256': sha(HERE / 'protocol.json'),
        'code_sha256': sha(__file__), 'comparisons': comparisons, 'effects': effects,
        'interpretation': 'Trading costs and unfilled orders affect returns, but these two changes did not close the performance gap. Does not prove a universal bound or isolate pure factor alpha; whole-share rounding, fixed target quantities and other account constraints remain.',
        'next_action': 'Complete the frozen M/R single-factor controls before designing another finite family; test whether quality/low-risk combination dilutes the underlying trend signal.',
        'new_factor_candidates': 0, 'original_failures_preserved': True, 'orders_enabled': False})
    print({'status': 'ALL_THREE_LAG_IN_ALL_FOUR', 'effects': effects})


if __name__ == '__main__':
    run()
