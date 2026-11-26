"""Read terminal native evidence and seal this failed/UNKNOWN research version."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import sqlite3

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(name, value):
    (HERE / name).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def main():
    assert not (HERE / 'evidence_manifest.json').exists()
    assert read(HERE / 'native_process_receipt.json')['actual_exit_code'] == 0
    for path, digest in read(HERE / 'account_implementation_freeze.json')['files'].items():
        assert sha(path) == digest, path
    accounts = read(HERE / 'runtime/accounts.json')
    assert len(accounts) == 4
    for row in accounts:
        run = Path(row['run_dir'])
        benches = read(run / 'bench_readback.json')
        assert len(benches) == row['actual_bench_rows']
        if row['key'].startswith('baseline'):
            assert row['status'] == 'ok' and len(benches) == 1
            assert len(row['original_financial_files_exact']) == 7
        else:
            assert row['status'] == 'error' and not benches
            assert row['calendar_cagr'] is None and row['max_drawdown'] is None
            assert 'UNKNOWN_REPURCHASE_SOURCE_CLOCK' in row['error']['stderr']
    with sqlite3.connect(f"file:{HERE / 'runtime/strategy_store.db'}?mode=ro", uri=True) as db:
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0] == 4
    save('completion.json', dict(status='terminal_native_baselines_verified_source_strategy_UNKNOWN',
         native_attempts=4, native_successes=2, actual_benches=2,
         source_strategy_successes=0, unplaced_source_clocks=274, final_tests_passed=59,
         new_Registry_definitions=0, new_factor_analysis_calls=0,
         new_HTTP=0, orders=0, services_changed=False, goal_complete=False))
    files = {str(p): sha(p) for p in sorted(HERE.rglob('*'))
             if p.is_file() and '__pycache__' not in p.parts
             and p.name not in {'evidence_manifest.json', 'seal.json'}
             and not p.name.endswith(('-wal', '-shm'))}
    save('evidence_manifest.json', dict(sealed_at=datetime.now(timezone.utc).isoformat(),
         files=files, logical_bytes=sum(Path(p).stat().st_size for p in files), goal_complete=False))
    for path, digest in files.items():
        assert sha(path) == digest, path
    save('seal.json', dict(status='sealed_and_read_back', files=len(files),
         manifest_sha256=sha(HERE / 'evidence_manifest.json'), goal_complete=False))
    print('SEALED', len(files), sha(HERE / 'evidence_manifest.json'))


if __name__ == '__main__':
    main()
