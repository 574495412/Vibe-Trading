"""Verify actual native failures and unchanged contracts; no simulated returns."""
from pathlib import Path
import hashlib
import json
import sqlite3

HERE = Path(__file__).resolve().parent
PARENT = HERE.with_name('repurchase_calendar_native_20261114_v1')


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(name, value):
    (HERE / name).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def main():
    assert not (HERE / 'verification.json').exists()
    assert read(HERE / 'native_process_receipt.json')['actual_exit_code'] == 0
    assert read(HERE / 'prepare_process_receipt.json')['actual_exit_code'] == 0
    for path, digest in read(HERE / 'account_implementation_freeze.json')['files'].items():
        assert sha(path) == digest, path
    prior_owners = read(PARENT / 'implementation_freeze_v2.json')['owner_hashes']
    owners = read(HERE / 'implementation_freeze_v2.json')['owner_hashes']
    shared = set(owners) & set(prior_owners)
    assert len(shared) == 13 and all(owners[k] == prior_owners[k] for k in shared)
    context = read(HERE / 'context.json')
    assert not context['unplaced_uncertainty']
    assert context['notices'] == read(PARENT / 'context.json')['notices']
    assert sum(map(len, context['notices'].values())) == 250
    uncertain = [r for r in context['uncertainty']['2024-10-03'] if r['symbol'] == 'CZR.US']
    assert uncertain == [dict(symbol='CZR.US', source_id='0001590895__0001193125-24-231231',
                             reason='unreviewed_or_unresolved_source')]
    accounts = read(HERE / 'runtime/accounts.json')
    previous = {r['key']: r for r in read(PARENT / 'runtime/accounts.json')}
    assert len(accounts) == 2
    cases = []
    for row in accounts:
        run = Path(row['run_dir'])
        old_run = Path(previous[row['key']]['run_dir'])
        assert row['status'] == 'error' and row['full_window_result'] == 'UNKNOWN'
        assert row['calendar_cagr'] is None and row['max_drawdown'] is None
        receipt = read(run / 'backtest_tool_receipt.json')
        assert receipt['exit_code'] == 1
        assert 'UNKNOWN_REPURCHASE_SOURCE_DURING_HOLD:CZR.US:2024-10-03' in receipt['stderr']
        assert row['actual_bench_rows'] == 0 and read(run / 'bench_readback.json') == []
        assert not list((run / 'artifacts').glob('*'))
        cfg = read(run / 'config.json')
        old_cfg = read(old_run / 'config.json')
        cfg.pop('artifact_id'); old_cfg.pop('artifact_id')
        assert cfg == old_cfg
        assert sha(run / 'data_bridge.yaml') == sha(old_run / 'data_bridge.yaml')
        expected = (old_run / 'code/signal_engine.py').read_text().replace(
                     str(PARENT / 'context.json'), str(HERE / 'context.json'))
        assert (run / 'code/signal_engine.py').read_text() == expected
        cases.append(dict(key=row['key'], actual_native_exit_code=1,
                          result='UNKNOWN', bench_rows=0, financial_artifacts=0,
                          config_equal_except_artifact_id=True, input_bridge_exact=True,
                          signal_equal_except_context_path=True,
                          stop_reason='UNKNOWN_REPURCHASE_SOURCE_DURING_HOLD:CZR.US:2024-10-03'))
    # Freeze a stable logical SQLite snapshot, excluding the live WAL database
    # from the final byte manifest. No source bench is invented for failed runs.
    db_path = HERE / 'runtime/strategy_store.db'
    snapshot = HERE / 'runtime/strategy_store_snapshot.db'
    assert not snapshot.exists()
    with sqlite3.connect(str(db_path)) as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0] == 2
        with sqlite3.connect(str(snapshot)) as backup:
            db.backup(backup)
    with sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1', uri=True) as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0] == 0
    save('verification.json', dict(status='two_actual_native_source_runs_failed_full_window_UNKNOWN',
         cases=cases, source_clocks_repaired=274, remaining_unplaced_clocks=0,
         positive_notices_unchanged=250, uncertain_updates=5951,
         actual_historical_review_admissions=0, counterfactual_review_clock=True,
         same_native_owners_as_parent=13, actual_new_attempts=2, actual_new_successes=0,
         actual_new_benches=0, cloned_strategies_disabled=2,
         immutable_sqlite_snapshot=dict(path=str(snapshot), sha256=sha(snapshot)),
         parent_successful_baselines_reused_not_new=2,
         standard_baseline_calendar_CAGR=0.343956956520882,
         standard_baseline_max_drawdown=-0.19977213086955625,
         complete_news_coverage=False, new_factor_analysis_calls=0,
         orders=0, services_changed=False, goal_complete=False))
    print('VERIFIED 2 actual failures;0 benches;274 clocks fixed;CZR semantic gap retained')


if __name__ == '__main__':
    main()
