"""Post-result read-only comparison of actual standard/stress account paths."""
from pathlib import Path
from common import HERE, read, save, sha


def main():
    assert not (HERE / 'cost_path_diagnostic.json').exists()
    r = read(HERE / 'results.json')
    rows = {a['cost']: a for a in r['accounts'] if a['policy'] == 'eg'}
    assert set(rows) == {'standard', 'stress'}
    config, trace = {}, {}
    dependencies = {}
    for cost, row in rows.items():
        run = Path(row['run_dir'])
        config[cost] = read(run / 'config.json')
        trace[cost] = read(run / 'artifacts/selector_state_trace.json')
        for name in ['config.json', 'artifacts/selector_state_trace.json', 'artifacts/fills.jsonl']:
            dependencies[str(run / name)] = sha(run / name)
    for name in ['us_commission', 'us_minimum_fee', 'slippage_us']:
        assert config['stress'][name] == config['standard'][name] * 2
    names, quantities, targets = [], [], []
    for a, b in zip(trace['standard'], trace['stress'], strict=True):
        assert a['timestamp'] == b['timestamp']
        day = a['timestamp'][:10]
        if set(a['state']['positions']) != set(b['state']['positions']):
            names.append(day)
        qa = {s: p['size'] for s, p in a['state']['positions'].items()}
        qb = {s: p['size'] for s, p in b['state']['positions'].items()}
        if qa != qb:
            quantities.append(day)
        if a['selected'] != b['selected']:
            targets.append(day)
    assert quantities and targets
    save(HERE / 'cost_path_diagnostic.json', dict(scope='Post-result read-only actual native trajectory comparison,not a rerun or full causal attribution',
        configured_commission_minfee_slippage_exactly_doubled=True,
        actual_funded_name_set_different_dates=names,
        actual_funded_quantity_different_dates=quantities,
        actual_target_weight_different_dates=targets,
        first_funded_quantity_difference=quantities[0], first_target_weight_difference=targets[0],
        fee_totals={cost: row['fees'] for cost, row in rows.items()},
        final_values={cost: row['final_value'] for cost, row in rows.items()},
        source_hashes=dependencies, financial_rules_changed=False, new_accounts=0,
        conclusion='Different actual cash/whole-share/funded-reference paths;higher stress CAGR doesnot establish that higher fees improve returns'))
    print('COST_PATHS', len(names), len(quantities), len(targets), targets[0], flush=True)


if __name__ == '__main__':
    main()
