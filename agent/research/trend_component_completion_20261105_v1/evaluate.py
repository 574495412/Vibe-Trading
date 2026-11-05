"""Complete comparisons using the original frozen component definitions."""
from datetime import datetime, timezone
from .register import HERE, TREND, read, save, sha


def run():
    assert read(HERE / 'account_audit/verification.json')['status'].startswith('PASS')
    rows, increments = [], []
    for cost in ['normal', 'double']:
        benchmark = read(TREND / 'screen_v1' / ('standard__' + cost + '__SPY_full_monthly.json'))['summary']['metrics']
        for name in read(HERE / 'protocol.json')['names']:
            path = HERE / 'runs' / ('standard__' + cost + '__' + name + '.json')
            a = read(path); stress = read(HERE / 'runs' / ('unresolved_cash_zero__' + cost + '__' + name + '.json'))
            assert a['summary']['full_window'] and stress['summary']['full_window']
            m = a['summary']['metrics']
            rows.append({'name': name, 'cost': cost, 'metrics': m,
                'SPY_gap_pp': 100 * (m['total_return'] - benchmark['total_return']),
                'holdout_SPY_gap_pp': 100 * (m['holdout_return'] - benchmark['holdout_return']),
                'calendar_blocks_beaten': sum(v > benchmark['calendar_returns'][y] for y, v in m['calendar_returns'].items()),
                'all_unresolved_assets_zero_return': stress['summary']['metrics']['total_return'],
                'source_path': str(path), 'source_sha256': sha(path)})
        for combo, component in [('momentum_quality', 'M_only_common'), ('momentum_low_risk', 'M_only_common'),
                                 ('risk_adjusted_momentum_quality', 'R_only_common')]:
            folder = 'screen_spinoff_v2' if combo == 'momentum_low_risk' else 'screen_v1'
            c = read(TREND / folder / ('standard__' + cost + '__' + combo + '.json'))['summary']['metrics']
            m = next(r['metrics'] for r in rows if r['name'] == component and r['cost'] == cost)
            increments.append({'combination': combo, 'component': component, 'cost': cost,
                'combination_minus_component_total_return_pp': 100 * (c['total_return'] - m['total_return']),
                'combination_minus_component_max_drawdown_pp': 100 * (c['max_drawdown'] - m['max_drawdown']),
                'other_component_controls_still_incomplete': True})
    save(HERE / 'evaluation.json', {'status': 'FROZEN_TREND_COMPONENTS_COMPLETE_ALL_BELOW_SPY_FULL_WINDOW',
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'code_sha256': sha(__file__),
        'controls': rows, 'combination_increments': increments, 'new_candidates': 0,
        'original_combinations_rejection_unchanged': True, 'orders_enabled': False})
    print({'controls': [{k: r[k] for k in ['name', 'cost', 'SPY_gap_pp', 'holdout_SPY_gap_pp']} for r in rows],
        'increments': increments})


if __name__ == '__main__':
    run()
