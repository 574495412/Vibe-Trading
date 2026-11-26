"""Read real native artifacts and SQLite; no independent return engine."""
from datetime import datetime, timezone
import math, sqlite3
import numpy as np
import pandas as pd
from common import HERE, read, save, sha


def main():
    assert not (HERE / 'native_verification.json').exists()
    result = read(HERE / 'native_results.json')
    assert result['attempts'] == result['completed_accounts'] == 6
    assert read(HERE / 'process_receipts.json')['native_accounts']['actual_exit_code'] == 0
    protocol = read(HERE / 'protocol.json')
    frozen = read(HERE / 'implementation_freeze.json')
    for name in ['files', 'inputs']:
        for path, digest in frozen[name].items():
            assert sha(path) == digest, path
    execution = read(HERE / 'execution_freeze.json')
    for name in ['owners', 'prepared_quote_files']:
        for path, digest in execution[name].items():
            assert sha(path) == digest, path
    assert sha(HERE / 'protocol.json') == execution['economic_protocol_sha256']
    for path, digest in protocol['original14financial_files_exact'].items():
        assert sha(path) == digest, path
    out = HERE / 'runtime/accounts'
    dbpath = out / 'strategy_store.db'
    snapshot = HERE / 'strategy_store_closed.sqlite'
    assert not snapshot.exists()
    with sqlite3.connect(dbpath.as_uri() + '?mode=ro', uri=True) as source:
        assert source.execute('pragma integrity_check').fetchone()[0] == 'ok'
        with sqlite3.connect(snapshot) as target:
            source.backup(target)
    db = sqlite3.connect(snapshot.as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    artifacts = {r['id']: dict(r) for r in db.execute('SELECT * FROM artifacts')}
    benches = [dict(r) for r in db.execute('SELECT * FROM bench_history')]
    assert len(artifacts) == len(benches) == 6
    hypotheses = {h['hypothesis_id']: h for h in read(out / 'hypotheses.json')}
    assert len(hypotheses) == 6
    checks = []
    for row in result['accounts']:
        run = __import__('pathlib').Path(row['run_dir'])
        assert artifacts[row['artifact_id']]['status'] == 'disabled'
        hypothesis = hypotheses[row['hypothesis_id']]
        assert hypothesis['status'] == 'rejected'
        assert len(hypothesis['run_cards']) == 1
        assert hypothesis['run_cards'][0]['backtest_run_dir'] == str(run)
        assert read(run / 'state.json')['status'] == 'success'
        receipt = read(run / 'backtest_tool_receipt.json')
        assert receipt['status'] == 'ok' and receipt['bench_record']['status'] == 'recorded'
        actual_bench = [b for b in benches if b['artifact_id'] == row['artifact_id']]
        assert len(actual_bench) == 1 and actual_bench[0]['bench_type'] == 'initial'
        bench = actual_bench[0]
        assert bench['run_dir'] == str(run)
        assert read(run / 'bench_readback.json')[0] == bench
        card = read(run / 'run_card.json')
        for item in card['artifacts']:
            file = run / item['path']
            assert file.stat().st_size == item['size_bytes']
            assert sha(file) == item['sha256'], str(file)
        eq = pd.read_csv(run / 'artifacts/equity.csv', index_col=0,
                         parse_dates=True, float_precision='round_trip')
        assert len(eq) == 877 and eq.index.is_unique and eq.index.is_monotonic_increasing
        assert str(eq.index[0].date()) == '2023-04-03'
        assert str(eq.index[-1].date()) == '2026-09-30'
        assert np.isfinite(eq.equity).all() and (eq.equity > 0).all()
        nav = np.r_[10000., eq.equity.to_numpy()]
        calendar = float((nav[-1] / nav[0]) ** (365.25 / (eq.index[-1] - eq.index[0]).days) - 1)
        dd = float((nav / np.maximum.accumulate(nav) - 1).min())
        assert calendar == row['calendar_cagr'] and dd == row['max_drawdown']
        assert math.isclose(dd, bench['max_drawdown'], abs_tol=1e-14)
        assert bench['annual_return'] == card['metrics']['annual_return']
        assert row['meets_50_25'] == (calendar >= .5 and dd >= -.25)
        if row['policy'] == 'baseline':
            from pathlib import Path
            old = read(HERE.parent / 'pairwise_rank_strategy_native_20261115_v1/protocol.json')
            for name, digest in old['original_financial_hashes'][row['cost']].items():
                assert sha(run / name) == digest
        checks.append(dict(key=row['key'], full_NAV_rows=len(eq),
                           checked_artifact_hashes=len(card['artifacts']),
                           calendar_cagr=calendar, max_drawdown=dd,
                           actual_SQLite_initial_bench_id=bench['id'],
                           native_252_bar_annual_return=bench['annual_return'],
                           final_equity=float(nav[-1]), native_warnings=card['warnings']))
    db.close()
    save(HERE / 'native_verification.json', dict(
        status='verified_six_actual_native_accounts_and_benches',
        verified_at=datetime.now(timezone.utc).isoformat(), accounts=checks,
        actual_attempts=6, completed_accounts=6, actual_initial_benches=6,
        NAV_rows=sum(c['full_NAV_rows'] for c in checks),
        frozen_owner_files=len(frozen['files']), frozen_inputs=len(frozen['inputs']),
        original_financial_files_exact=14, snapshot_sha256=sha(snapshot),
        rejected_hypotheses=6, disabled_artifacts=6,
        calendar_CAGR_is_derived_only_from_native_NAV=True,
        native_252_bar_metric_retained_separately=True,
        independent_OOS=False, goal_complete=False))
    print('VERIFIED_NATIVE_IBS', len(checks), sum(c['full_NAV_rows'] for c in checks), flush=True)


if __name__ == '__main__':
    main()
