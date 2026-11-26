"""Read and reconcile actual native runs/SQLite benches; no substitute account."""
import json
import os
from pathlib import Path
import sqlite3

import pandas as pd

from common import HERE, read, save, sha


def main():
    receipt = read(HERE / 'runtime/inputs/receipt.json')
    assert receipt['status'] == 'complete'
    validation = read(HERE / 'evaluation_contract.json')
    prepared = read(HERE / 'runtime/inputs_recent/prepared.json')
    assert sha(HERE / 'protocol.json') == prepared['protocol_sha256']
    for path, digest in prepared['source_and_input_hashes'].items():
        assert sha(path) == digest, path
    batch = HERE / 'runtime/accounts_v1'
    completion = read(batch / 'completion.json')
    rows = read(batch / 'accounts.json')
    assert len(rows) == completion['attempts'] == validation['expected_native_accounts'] == 6
    assert {(r['policy'], r['cost'], r['claim']) for r in rows} == {
        (p, c, 'zero') for p in validation['policies'] for c in validation['costs']}
    assert completion['orders_submitted'] == completion['services_changed'] == 0
    protocol = read(batch / 'protocol.json')
    parent = read(HERE.parent / 'us_risk_budget_price_return_native_20261111_v1/results.json')
    original = {r['cost']: r for r in parent['accounts'] if r['policy'] == 'adaptive'}
    from audit_cash import audit_account
    audits, controls = [], []
    bench_count = 0
    with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in rows:
            if not row.get('artifact_id') or not row.get('run_dir'):
                audits.append(dict(row, complete=False, return_evidence='UNKNOWN', meets_50_25=None))
                continue
            run = Path(row['run_dir'])
            if not (run / 'backtest_tool_receipt.json').exists() or not (run / 'state.json').exists():
                assert row['status'] != 'ok'
                assert db.execute('SELECT COUNT(*) FROM bench_history WHERE artifact_id=?',
                                  (row['artifact_id'],)).fetchone()[0] == 0
                audits.append(dict(row, complete=False, return_evidence='UNKNOWN',
                                   failure_reason='native_workflow_did_not_produce_account', meets_50_25=None))
                continue
            item = dict(prepared['markets']['US'], score_policy=row['policy'])
            audit = audit_account(row, item, protocol, db)
            if audit['complete']:
                cfg = read(run / 'config.json')
                assert cfg['initial_cash'] == 10000 and cfg['evaluation_start_date'] == '2023-04-03' and cfg['end_date'] == '2026-09-30'
                assert cfg['leverage'] == 1 and cfg['us_cash_account'] and cfg['us_whole_shares']
                assert cfg['research_account_return_basis'] == 'net_price_return_excluding_all_cash_dividends'
                assert not any(e['kind'] in {'dividend', 'cash_dividend'} for e in cfg['us_corporate_actions'])
                bench_count += 1
                audit.update(meets_50_25=audit['calendar_cagr'] >= .5 and audit['max_drawdown'] >= -.25,
                             actual_sqlite_initial_bench=True, all_cash_dividends_excluded=True)
                if row['policy'] == 'baseline':
                    old = Path(original[row['cost']]['run_dir']) / 'artifacts'
                    for name in ['equity.csv', 'positions.csv', 'target_positions.csv']:
                        a = pd.read_csv(run / 'artifacts' / name, index_col=0, parse_dates=True, float_precision='round_trip')
                        b = pd.read_csv(old / name, index_col=0, parse_dates=True, float_precision='round_trip')
                        pd.testing.assert_frame_equal(a, b, check_exact=True)
                    controls.append(dict(cost=row['cost'], new_run=str(run), original_run=str(old.parent),
                                         full_equity_positions_targets_exact=True))
            else:
                audit['meets_50_25'] = None
            audits.append(audit)
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0] == bench_count
        artifacts = [dict(r) for r in db.execute('SELECT id,type,status FROM artifacts')]
    assert bench_count == completion['tool_success']
    # Disable only isolated historical research artifacts; never a shared store.
    os.environ.update(VIBE_TRADING_HOME=str(batch), VIBE_TRADING_HYPOTHESES_PATH=str(batch / 'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch / 'strategy_store.db'),
        VIBE_TRADING_ALLOWED_RUN_ROOTS=str(batch), VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve() == (batch / 'strategy_store.db').resolve()
    lifecycle = []
    for artifact in artifacts:
        if artifact['status'] != 'disabled':
            result = json.loads(SdmStatusTool().execute(action='disable', artifact_id=artifact['id'],
                reason='Frozen material-agreement historical research only;not deployment approval'))
            assert result['status'] == 'ok', result
            lifecycle.append(result)
    save(batch / 'final_disable_receipts.json', lifecycle)
    with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
        assert all(r[0] == 'disabled' and r[1] for r in db.execute('SELECT status,disabled_at FROM artifacts'))
    by_case = {(a['policy'], a['cost']): a for a in audits}
    comparisons = []
    for cost in validation['costs']:
        candidate, baseline, neutral = [by_case[(name, cost)] for name in ['agreement_blend', 'baseline', 'neutral_control']]
        if not all(a['complete'] for a in (candidate, baseline, neutral)):
            comparisons.append(dict(cost=cost, complete=False, return_evidence='UNKNOWN'))
            continue
        same = {}
        for name in ['equity.csv', 'positions.csv', 'target_positions.csv', 'fills.jsonl',
                     'cash_account_journal.json', 'corporate_action_journal.json']:
            ca = Path(candidate['run_dir']) / 'artifacts' / name
            na = Path(neutral['run_dir']) / 'artifacts' / name
            same[name] = sha(ca) == sha(na)
        comparisons.append(dict(cost=cost, complete=True,
            calendar_cagr_over_baseline=candidate['calendar_cagr']-baseline['calendar_cagr'],
            calendar_cagr_over_same_mask_neutral=candidate['calendar_cagr']-neutral['calendar_cagr'],
            candidate_and_neutral_financial_files_identical=same,
            explicit_agreement_response_value_changes_observed=not all(same.values()),
            scope='Same-mask control retains agreement-availability information;not all news absent'))
    diagnostics = read(HERE / 'runtime/inputs_recent/factor_receipts.json')
    assert len(diagnostics) == 15 and all(d['result']['status'] == 'ok' for d in diagnostics)
    raw = next(d['result'] for d in diagnostics if d['split'] == 'all' and d['factor'] == validation['factor_ids'][0])
    gate = validation['factor_analysis']['predictive_gate']
    predictive = dict(ic_mean=raw['ic_mean'], ir=raw['ir'], positive_ratio=raw['ic_positive_ratio'],
        passed=raw['ic_mean'] >= gate['ic_mean_gte'] and raw['ir'] >= gate['ir_gte']
               and raw['ic_positive_ratio'] >= gate['positive_ratio_gte'])
    standard = by_case[('agreement_blend', 'standard')]
    comparison = next(c for c in comparisons if c['cost'] == 'standard')
    qualifies = bool(standard.get('meets_50_25') and predictive['passed'] and comparison['complete']
                     and comparison['calendar_cagr_over_baseline'] > 0
                     and comparison['calendar_cagr_over_same_mask_neutral'] > 0)
    result = dict(accounts=audits, actual_initial_benches=bench_count, planned_accounts=6,
        exact_original_controls=controls, comparisons=comparisons, raw_predictive_gate=predictive,
        factor_analysis_calls=15, candidate_meets_frozen_research_gates=qualifies,
        independent_oos=False, production_eligible=False, goal_complete=False,
        data_first_seen_certified=False, source_limitations=validation['limitations'])
    save(HERE / 'results.json', result)
    print(json.dumps(dict(actual_initial_benches=bench_count, candidate_meets_frozen_research_gates=qualifies,
                         raw_predictive_gate=predictive, accounts=[{k:a.get(k) for k in [
                         'policy','cost','complete','calendar_cagr','max_drawdown','meets_50_25']} for a in audits])), flush=True)


if __name__ == '__main__':
    main()
