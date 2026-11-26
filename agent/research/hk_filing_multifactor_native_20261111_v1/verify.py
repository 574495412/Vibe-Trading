"""Independent full native-account readback and prespecified gate evaluation."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
from common import HERE, ROOT, read, save, sha


def main():
    prepared_dir = HERE / 'runtime/inputs_v4'; batch = HERE / 'runtime/accounts_v1'
    prep = read(prepared_dir / 'prepared.json'); protocol = read(HERE / 'protocol.json')
    assert prep['protocol_sha256'] == sha(HERE / 'protocol.json')
    manifest = read(batch / 'batch_manifest.json')
    for path, digest in {**prep['source_and_input_hashes'], **manifest['source_hashes']}.items():
        assert sha(path) == digest, path
    for path, digest in prep['markets']['HK']['input_hashes'].items():
        assert sha(path) == digest, path
    accounts = read(batch / 'accounts.json')
    expected = {(p, c, q) for p in protocol['markets']['HK']['policies'] for c in protocol['costs'] for q in protocol['claim_scenarios']}
    assert len(accounts) == len(expected) == 12
    assert {(r['policy'], r['cost'], r['claim']) for r in accounts} == expected
    spec = importlib.util.spec_from_file_location('current_hk_account_audit', HERE / 'audit_cash.py')
    audit = importlib.util.module_from_spec(spec); spec.loader.exec_module(audit)
    rows = []
    with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in accounts:
            local = deepcopy(protocol)
            local['markets']['HK'].update(protocol.get('policy_overrides', {}).get(row['policy'], {}))
            checked = audit.audit_account(row, prep['markets']['HK'], local, db)
            rows.append(checked)
            print('AUDITED', row['key'], checked['complete'], flush=True)
        benches = db.execute('select count(*) from bench_history').fetchone()[0]
    assert benches == sum(r['complete'] for r in rows)
    screen = read(HERE / 'screen_summary.json')
    predictive = [r for r in screen['results'] if r['factor'] in protocol['factor_ids'] and r['split'] in {'train', 'replay'}]
    predictive_gate = len(predictive) == 4 and all(r['descriptive_gate'] for r in predictive)
    comparisons = []
    for cost in protocol['costs']:
        for claim in protocol['claim_scenarios']:
            candidate, momentum, benchmark = [next(r for r in rows if r['policy'] == p and r['cost'] == cost and r['claim'] == claim) for p in ['filing', 'momentum', 'benchmark']]
            item = {'cost': cost, 'claim': claim, 'complete': all(r['complete'] for r in [candidate, momentum, benchmark]), 'economic_gate': False}
            if item['complete']:
                item.update(cagr_delta_vs_momentum=candidate['calendar_cagr'] - momentum['calendar_cagr'],
                            cagr_delta_vs_benchmark=candidate['calendar_cagr'] - benchmark['calendar_cagr'],
                            drawdown_improvement_vs_momentum=candidate['max_drawdown'] - momentum['max_drawdown'],
                            replay_return_delta_vs_benchmark=candidate['segments']['replay']['total_return'] - benchmark['segments']['replay']['total_return'])
                item['economic_gate'] = bool(candidate['total_return'] > 0 and candidate['max_drawdown'] >= -.35
                    and item['cagr_delta_vs_momentum'] > 0 and item['cagr_delta_vs_benchmark'] > 0 and item['replay_return_delta_vs_benchmark'] > 0)
            comparisons.append(item)
    economic_gate = all(r['economic_gate'] for r in comparisons)
    decisions = {'HK_filing': {'complete': all(r['complete'] for r in rows), 'economic_gate': economic_gate,
                              'train_and_replay_component_factor_gate': predictive_gate,
                              'historical_candidate': bool(economic_gate and predictive_gate),
                              'independent_oos': False, 'production_eligible': False}}
    payload = {'batch': str(batch), 'prepared': str(prepared_dir), 'protocol_sha256': sha(HERE / 'protocol.json'),
               'accounts': rows, 'comparisons': comparisons, 'decisions': decisions,
               'verification': {'actual_sqlite_bench': benches, 'source_hashes': True, 'native_account_audit': True,
                    'equity_rows': sum(r.get('equity_rows', 0) for r in rows), 'fills': sum(r.get('fill_count', 0) for r in rows),
                    'target_cells': sum(r.get('target_cells_checked', 0) for r in rows),
                    'maximum_nav_error': max(r.get('max_nav_error', 0) for r in rows),
                    'maximum_cash_error': max(r.get('max_cash_error', 0) for r in rows)},
               'audit_sources': {str(p): sha(p) for p in [Path(__file__), HERE / 'audit_cash.py', HERE / 'common.py']},
               'broader_goal_complete': False, 'orders_submitted': 0, 'services_changed': 0}
    save(HERE / 'results.json', payload); save(batch / 'verified_results.json', payload)
    subprocess.run([sys.executable, str(HERE / 'evaluate_lifecycle.py'), '--batch', str(batch)], check=True)
    print('DECISIONS', decisions, flush=True)


if __name__ == '__main__':
    main()
