"""Audit actual native ledgers and benches, then apply the frozen gates."""
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from common import HERE, ROOT, read, save, sha


def main():
    out = HERE / 'runtime/accounts_v3'
    prep = read(HERE / 'runtime/inputs_v5/prepared.json')
    protocol = read(out / 'protocol.json')
    assert sha(HERE / 'protocol.json') == prep['protocol_sha256']
    batches = [(out, market, prep) for market in protocol['markets']]
    rows = []
    for batch, market, prepared in batches:
        manifest = read(batch / 'batch_manifest.json')
        for path, digest in {**prepared['source_and_input_hashes'], **manifest['source_hashes']}.items():
            assert sha(path) == digest, path
        for data in prepared['markets'].values():
            for path, digest in data['input_hashes'].items():
                assert sha(path) == digest, path
        rows.extend({**row, 'batch': str(batch)} for row in read(batch / 'accounts.json') if row['market'] == market)
    expected = {(m, p, c) for m, rules in protocol['markets'].items() for p in rules['policies'] for c in protocol['costs']}
    assert len(rows) == len(expected) == 16
    assert {(r['market'], r['policy'], r['cost']) for r in rows} == expected
    owner = HERE.parent / 'github_candidates_data_20261110_v2/audit_cash.py'
    spec = importlib.util.spec_from_file_location('independent_cash_audit', owner)
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    audited = []
    for batch, market, prepared in batches:
        with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row
            for row in rows:
                if row['market'] != market:
                    continue
                local = deepcopy(protocol)
                local['markets'][market].update(protocol.get('policy_overrides', {}).get(row['policy'], {}))
                audited.append(audit.audit_account(row, prepared['markets'][market], local, db))
                print('AUDITED', row['key'], audited[-1]['complete'], flush=True)
    comparisons, decisions = [], {}
    screen = read(HERE / 'screen_summary.json')
    for market in protocol['markets']:
        for policy in ('defensive2', 'liquidity3'):
            cases = []
            for cost in protocol['costs']:
                sample = next(r for r in audited if r['market'] == market and r['policy'] == policy and r['cost'] == cost)
                momentum = next(r for r in audited if r['market'] == market and r['policy'] == 'momentum' and r['cost'] == cost)
                benchmark = next(r for r in audited if r['market'] == market and r['policy'] == 'benchmark' and r['cost'] == cost)
                case = {'market': market, 'policy': policy, 'cost': cost, 'complete': all(r['complete'] for r in [sample, momentum, benchmark])}
                if case['complete']:
                    defensive = next(r for r in audited if r['market'] == market and r['policy'] == 'defensive2' and r['cost'] == cost)
                    case.update(cagr_delta_vs_momentum=sample['calendar_cagr'] - momentum['calendar_cagr'],
                                cagr_delta_vs_benchmark=sample['calendar_cagr'] - benchmark['calendar_cagr'],
                                drawdown_improvement_vs_momentum=sample['max_drawdown'] - momentum['max_drawdown'],
                                replay_return_delta_vs_benchmark=sample['segments']['replay']['total_return'] - benchmark['segments']['replay']['total_return'])
                    if defensive['complete']:
                        case['descriptive_cagr_delta_vs_defensive2'] = sample['calendar_cagr'] - defensive['calendar_cagr']
                        case['descriptive_drawdown_improvement_vs_defensive2'] = sample['max_drawdown'] - defensive['max_drawdown']
                    case['economic_gate'] = bool(sample['total_return'] > 0 and sample['max_drawdown'] >= -.35
                                                 and case['cagr_delta_vs_momentum'] > 0 and case['cagr_delta_vs_benchmark'] > 0
                                                 and case['replay_return_delta_vs_benchmark'] > 0)
                else:
                    case['economic_gate'] = False
                comparisons.append(case)
                cases.append(case)
            factors = protocol['components'][policy]
            factor_checks = [r for r in screen['results'] if r['market'] == market and r['factor'] in factors
                             and r['horizon'] == 21 and r['split'] in ('train', 'replay')]
            predictive_gate = len(factor_checks) == 2 * len(factors) and all(r['descriptive_gate'] for r in factor_checks)
            economic_gate = all(c['economic_gate'] for c in cases)
            decisions[market + '_' + policy] = {'complete': all(c['complete'] for c in cases), 'economic_gate': economic_gate,
                                               'train_and_replay_component_factor_gate': predictive_gate,
                                               'historical_candidate': bool(economic_gate and predictive_gate),
                                               'independent_oos': False, 'production_eligible': False}
    payload = {'protocol_sha256': sha(HERE / 'protocol.json'), 'batch': str(out), 'accounts': audited,
               'comparisons': comparisons, 'decisions': decisions,
               'verification': {'actual_sqlite_bench': True, 'hashes': True, 'independent_target_cash_fill_nav': True,
                                'equity_rows': sum(r.get('equity_rows', 0) for r in audited),
                                'fills': sum(r.get('fill_count', 0) for r in audited),
                                'target_cells': sum(r.get('target_cells_checked', 0) for r in audited),
                                'maximum_nav_error': max(r.get('max_nav_error', 0) for r in audited),
                                'maximum_cash_error': max(r.get('max_cash_error', 0) for r in audited)},
               'audit_sources': {str(p): sha(p) for p in [Path(__file__), owner, HERE / 'common.py']},
               'native_attempts_including_excluded': 40, 'excluded_clock_contract_accounts': 24,
               'orders_submitted': 0, 'services_changed': 0, 'broader_return_drawdown_goal_complete': False}
    save(HERE / 'results.json', payload)
    save(out / 'verified_results.json', payload)
    for batch in dict.fromkeys(batch for batch, _, _ in batches):
        subprocess.run([sys.executable, str(HERE / 'evaluate_lifecycle.py'), '--batch', str(batch), '--market', 'ALL'], check=True)
    save(HERE / 'verification.json', payload['verification'])
    print('DECISIONS', decisions, flush=True)


if __name__ == '__main__':
    main()
