"""Seal contemporaneous independent audits and compare original native accounts."""
import json
import os
from pathlib import Path
import sqlite3
import sys

import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha


def main():
    out = HERE / 'runtime/accounts_v1'
    prep = read(HERE / 'runtime/inputs_v1/prepared.json')
    protocol = read(out / 'protocol.json')
    manifest = read(out / 'batch_manifest.json')
    for path, digest in {**prep['source_and_input_hashes'], **manifest['source_hashes']}.items():
        assert sha(path) == digest, path
    assert sha(HERE / 'protocol.json') == prep['protocol_sha256']
    for p in prep['markets']['US']['input_hashes']:
        assert sha(p) == prep['markets']['US']['input_hashes'][p]
    rows = read(out / 'accounts.json')
    audited = read(out / 'per_account_audits.json')
    expected = {(p, c, v) for p in protocol['markets']['US']['policies'] for c in protocol['costs'] for v in protocol['claim_scenarios']}
    assert len(rows) == len(audited) == len(expected) == 20
    assert {(r['policy'], r['cost'], r['claim']) for r in rows} == expected
    assert {r['key'] for r in rows} == {r['key'] for r in audited}
    old = HERE.parent / 'topk_dropout_native_20261106_v1/runtime'
    reference = {'momentum': (old / 'factor_round_7_lineage', 'drop1'),
                 'acceleration': (old / 'aggressive_round_v1', 'acceleration_overlay'),
                 'filing': (old / 'factor_round_7_lineage', 'filing_overlay'),
                 'combined': (old / 'acceleration_filing_v1', 'acceleration_filing')}
    artifacts, parity = {}, []
    with sqlite3.connect((out / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in audited:
            assert row['complete'] and row['status'] == 'ok' and row['selection_sessions'] == 42 and row['maximum_elective_replacements'] <= 1
            run = Path(row['run_dir'])
            provenance = read(run / 'research_provenance.json')
            for name, key in [('config.json', 'config_sha256'), ('code/signal_engine.py', 'signal_sha256'), ('data_bridge.yaml', 'bridge_sha256')]:
                assert sha(run / name) == provenance[key]
            assert read(run / 'state.json')['status'] == 'success'
            receipt = read(run / 'backtest_tool_receipt.json')
            assert receipt['status'] == 'ok' and receipt['bench_record']['status'] == 'recorded'
            bench = db.execute('select * from bench_history where artifact_id=?', (row['artifact_id'],)).fetchall()
            assert len(bench) == 1 and bench[0]['run_dir'] == str(run) and bench[0]['bench_type'] == 'initial'
            equity = pd.read_csv(run / 'artifacts/equity.csv', index_col=0, parse_dates=True, float_precision='round_trip')
            cfg = read(run / 'config.json')
            assert str(equity.index[0].date()) == '2023-04-03' and str(equity.index[-1].date()) == '2026-09-30'
            assert cfg['us_unknown_cash_claim_value'] == row['claim']
            values = np.r_[cfg['initial_cash'], equity.equity.to_numpy()]
            measured = values[-1] / values[0] - 1
            assert abs(measured - row['total_return']) < 1e-12
            assert abs((values / np.maximum.accumulate(values) - 1).min() - row['max_drawdown']) < 1e-12
            for field, value in [('annual_return', row['native_annual_return']), ('max_drawdown', row['max_drawdown']), ('sharpe', row['sharpe'])]:
                assert abs(bench[0][field] - value) < 2e-6
            artifacts[row['key']] = {str(p): sha(p) for p in [run / 'artifacts/equity.csv', run / 'artifacts/fills.jsonl',
                run / 'artifacts/target_positions.csv', run / 'artifacts/cash_account_journal.json', run / 'artifacts/corporate_action_journal.json', run / 'independent_selection_audit.json']}
            if row['policy'] != 'benchmark':
                folder, mode = reference[row['policy']]
                (previous,) = [r for r in read(folder / 'accounts.json') if r['mode'] == mode and r['cost'] == row['cost'] and r['claim'] == row['claim']]
                previous_run = Path(previous['run_dir'])
                previous_eq = pd.read_csv(previous_run / 'artifacts/equity.csv', index_col=0, parse_dates=True, float_precision='round_trip')
                assert equity.index.equals(previous_eq.index)
                error = float((equity[['ret', 'equity', 'drawdown']] - previous_eq[['ret', 'equity', 'drawdown']]).abs().max().max())
                old_fills = [json.loads(s) for s in (previous_run / 'artifacts/fills.jsonl').read_text().splitlines()]
                new_fills = [json.loads(s) for s in (run / 'artifacts/fills.jsonl').read_text().splitlines()]
                fill_parity = len(old_fills) == len(new_fills)
                if fill_parity:
                    for a, b in zip(old_fills, new_fills, strict=True):
                        fill_parity &= all(a[k] == b[k] for k in ['timestamp', 'symbol', 'signed_quantity', 'execution_price', 'fee', 'notional', 'reason'])
                parity.append({'key': row['key'], 'previous_run_dir': str(previous_run), 'maximum_account_column_error': error,
                               'accounting_columns_equal': bool(error < 1e-8), 'core_fill_fields_exactly_equal': bool(fill_parity),
                               'previous_equity_sha256': sha(previous_run / 'artifacts/equity.csv'),
                               'note': 'Implicit benchmark/active-return columns may change when SPY is added; actual account NAV and fills compared explicitly'})
    comparisons, scenarios = [], []
    for cost in protocol['costs']:
        for claim in protocol['claim_scenarios']:
            def get(policy):
                return next(r for r in audited if r['policy'] == policy and r['cost'] == cost and r['claim'] == claim)
            candidate, spy = get('combined'), get('benchmark')
            case = {'cost': cost, 'claim': claim, 'cagr_above_spy': candidate['calendar_cagr'] > spy['calendar_cagr'],
                    'drawdown_within_35pct': candidate['max_drawdown'] >= -.35}
            for arm in ['momentum', 'acceleration', 'filing']:
                control = get(arm)
                comparison = {'cost': cost, 'claim': claim, 'control': arm,
                              'cagr_increment': candidate['calendar_cagr'] - control['calendar_cagr'],
                              'drawdown_improvement': candidate['max_drawdown'] - control['max_drawdown']}
                comparison['both_improve'] = comparison['cagr_increment'] > 0 and comparison['drawdown_improvement'] > 0
                comparisons.append(comparison)
                case[arm + '_both_improve'] = comparison['both_improve']
            case['historical_account_gate'] = all(case[k] for k in ['cagr_above_spy', 'drawdown_within_35pct', 'acceleration_both_improve', 'filing_both_improve'])
            scenarios.append(case)
    factor = next(r['result'] for r in read(HERE / 'screen_summary.json')['results'] if r['factor'] == 'combined' and r['split'] == 'all')
    prediction_gate = factor.get('ic_mean', 0) > .03 and factor.get('ir', 0) > .5
    payload = {'accounts': audited, 'old_account_parity': parity, 'comparisons': comparisons, 'scenarios': scenarios,
               'historical_account_gate': all(s['historical_account_gate'] for s in scenarios),
               'full_pool_predictive_gate': bool(prediction_gate), 'independent_oos': False, 'production_eligible': False,
               'verification': {'source_hashes': True, 'actual_sqlite_bench': True, 'contemporaneous_independent_cash_fill_nav_audit': True,
                    'equity_rows': sum(r['equity_rows'] for r in audited), 'fills': sum(r['fill_count'] for r in audited),
                    'target_cells': sum(r['target_cells_checked'] for r in audited),
                    'selection_sessions': sum(r['selection_sessions'] for r in audited),
                    'maximum_nav_error': max(r['max_nav_error'] for r in audited), 'maximum_cash_error': max(r['max_cash_error'] for r in audited)},
               'financial_artifact_hashes': artifacts, 'verifier_sha256': sha(Path(__file__)), 'orders_submitted': 0, 'services_changed': 0, 'broader_goal_complete': False}
    save(HERE / 'results.json', payload)
    save(HERE / 'verification.json', payload['verification'])
    save(out / 'verified_results.json', payload)
    # Preserve favorable historical evidence while keeping all research records
    # disabled. Prediction failure is not erased by concentrated-account profit.
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / 'hypotheses.json'), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / 'strategy_store.db'))
    sys.path.insert(0, str(ROOT / 'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve() == out / 'strategy_store.db'
    lifecycle = []
    for row in rows:
        reason = 'Historical reference only; prior-selected winner, weak full-pool IC/IR and missing independent validation. No paper/live promotion.'
        disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=row['artifact_id'], reason=reason))
        updated = json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'], status='exploring', invalidation_notes=reason))
        assert disabled['status'] == updated['status'] == 'ok'
        lifecycle.append({'key': row['key'], 'disabled': disabled, 'hypothesis': updated})
    factors = []
    for row in read(out / 'factor_registration.json')['factors']:
        disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=row['artifact_id'], reason='Retain unpromoted original factor evidence'))
        assert disabled['status'] == 'ok'
        factors.append(disabled)
    save(out / 'evaluation_receipts.json', {'strategies': lifecycle, 'factors': factors})
    print('VERIFIED', len(rows), 'historical_gate', payload['historical_account_gate'], 'prediction_gate', prediction_gate, 'parity', sum(p['accounting_columns_equal'] for p in parity), '/', len(parity), flush=True)


if __name__ == '__main__':
    main()
