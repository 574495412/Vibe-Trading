"""Verify the complete native accounts, then evaluate frozen comparable cohorts."""
from copy import deepcopy
from dataclasses import replace
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
from common import HERE, ROOT, read, save, sha


def main():
    out = HERE / 'runtime/accounts_v1'
    prep = read(HERE / 'runtime/inputs_v1/prepared.json')
    protocol = read(out / 'protocol.json')
    manifest = read(out / 'batch_manifest.json')
    for path, digest in {**prep['source_and_input_hashes'], **manifest['source_hashes']}.items():
        assert sha(path) == digest, path
    assert sha(HERE / 'protocol.json') == prep['protocol_sha256']
    for data in prep['markets'].values():
        for path, digest in data['input_hashes'].items():
            assert sha(path) == digest, path
    rows = read(out / 'accounts.json')
    expected = {(h, p, c) for h in protocol['native_account_horizons'] for p in protocol['markets']['US']['policies'] for c in protocol['costs']}
    assert len(rows) == len(expected) == 16 and {(r['horizon'], r['policy'], r['cost']) for r in rows} == expected
    owner = HERE.parent / 'github_candidates_data_20261110_v2/audit_cash.py'
    spec = importlib.util.spec_from_file_location('independent_native_cash_audit', owner)
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    audited = []
    with sqlite3.connect((out / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in rows:
            local = deepcopy(protocol)
            local['markets']['US'].update(protocol['policy_overrides'].get(row['policy'], {}))
            audited.append(audit.audit_account(row, prep['markets']['US'], local, db))
            print('AUDITED', row['key'], audited[-1]['complete'], flush=True)
    screen = read(HERE / 'screen_summary.json')
    decisions, comparisons = {}, []
    for horizon in protocol['native_account_horizons']:
        for policy in ['quality2', 'investment3']:
            cases = []
            for cost in protocol['costs']:
                def get(p):
                    return next(r for r in audited if r['horizon'] == horizon and r['policy'] == p and r['cost'] == cost)
                sample, control, benchmark = get(policy), get('momentum'), get('benchmark')
                case = {'horizon': horizon, 'policy': policy, 'cost': cost, 'complete': all(r['complete'] for r in [sample, control, benchmark]), 'economic_gate': False}
                if case['complete']:
                    case.update(cagr_delta_vs_momentum=sample['calendar_cagr'] - control['calendar_cagr'],
                                cagr_delta_vs_benchmark=sample['calendar_cagr'] - benchmark['calendar_cagr'],
                                drawdown_improvement_vs_momentum=sample['max_drawdown'] - control['max_drawdown'],
                                replay_return_delta_vs_benchmark=sample['segments']['replay']['total_return'] - benchmark['segments']['replay']['total_return'])
                    case['economic_gate'] = bool(sample['total_return'] > 0 and sample['max_drawdown'] >= -.35
                                                 and case['cagr_delta_vs_momentum'] > 0 and case['cagr_delta_vs_benchmark'] > 0
                                                 and case['replay_return_delta_vs_benchmark'] > 0)
                comparisons.append(case)
                cases.append(case)
            components = protocol['components'][policy]
            checks = [r for r in screen['results'] if r['factor'] in components and r['horizon'] == 21 and r['split'] in ('train', 'replay')]
            predictive = len(checks) == len(components) * 2 and all(r['descriptive_gate'] for r in checks)
            economic = all(c['economic_gate'] for c in cases)
            decisions[f'{horizon}_{policy}'] = {'complete': all(c['complete'] for c in cases), 'economic_gate': economic,
                'fixed_21_label_predictive_gate': predictive, 'historical_candidate': bool(economic and predictive),
                'independent_oos': False, 'production_eligible': False}
    summary = {'accounts': audited, 'decisions': decisions, 'comparisons': comparisons,
        'verification': {'actual_sqlite_bench': True, 'source_hashes': True, 'independent_target_cash_fill_nav': True,
                         'equity_rows': sum(r.get('equity_rows', 0) for r in audited), 'fills': sum(r.get('fill_count', 0) for r in audited),
                         'target_cells': sum(r.get('target_cells_checked', 0) for r in audited),
                         'maximum_nav_error': max(r.get('max_nav_error', 0) for r in audited),
                         'maximum_cash_error': max(r.get('max_cash_error', 0) for r in audited)},
        'audit_sources': {str(p): sha(p) for p in [Path(__file__), owner, HERE / 'common.py']},
        'input_audit': read(HERE / 'runtime/input_audit.json'), 'orders_submitted': 0, 'services_changed': 0, 'broader_goal_complete': False}
    save(HERE / 'results.json', summary)
    save(HERE / 'verification.json', summary['verification'])
    save(out / 'verified_results.json', summary)
    # One fresh process, one store. Env is set before importing the native tools.
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / 'hypotheses.json'), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / 'strategy_store.db'))
    sys.path.insert(0, str(ROOT / 'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve() == out / 'strategy_store.db'
    lifecycle = []
    for row in rows:
        decision = decisions.get(f"{row['horizon']}_{row['policy']}")
        status = 'exploring' if decision is None or decision['historical_candidate'] else 'rejected'
        reason = 'Research only; retain frozen failures, vintage/source limits and missing independent validation; no paper/live promotion'
        disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=row['artifact_id'], reason=reason))
        hypothesis = json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'], status=status, invalidation_notes=reason))
        assert disabled['status'] == hypothesis['status'] == 'ok'
        lifecycle.append({'key': row['key'], 'disabled': disabled, 'hypothesis': hypothesis})
    factor_receipts = []
    for factor in read(out / 'factor_registration.json')['factors']:
        artifact = get_store().get_artifact(factor['artifact_id'])
        previous = artifact.source_url
        artifact = replace(artifact, source_url=protocol['research_sources'][1 if factor['registry_id'] == 'fund_gross_profitability' else 0])
        assert get_store().update_artifact(artifact) is not None
        assert get_store().get_artifact(artifact.id).source_url == artifact.source_url
        disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=artifact.id, reason='Unpromoted native component; all predictive diagnostics preserved'))
        assert disabled['status'] == 'ok'
        factor_receipts.append({'artifact_id': artifact.id, 'previous_source_url': previous, 'correct_component_source_url': artifact.source_url, 'disabled': disabled})
    save(out / 'evaluation_receipts.json', {'strategies': lifecycle, 'factors': factor_receipts})
    print('DECISIONS', decisions, flush=True)


if __name__ == '__main__':
    main()
