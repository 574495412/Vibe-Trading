"""Seal completed MEDIUM_REVERSAL evidence; stdout must be redirected outside this folder."""
from contextlib import closing
from datetime import datetime, timezone
import sqlite3
from common import HERE, read, save, sha


def main():
    destination = HERE / 'evidence_manifest.json'
    assert not destination.exists()
    result = read(HERE / 'results.json')
    frozen = read(HERE / 'implementation_freeze.json')
    assert result['actual_factor_analysis_calls'] == 3
    assert result['actual_native_accounts'] == result['actual_initial_benches'] == 0
    assert result['new_Registry_research_definitions'] == 1
    assert result['new_accepted_stock_alphas'] == 0 and not result['goal_complete']
    deps = {**frozen['owner_hashes'], **frozen['input_hashes'],
            **read(HERE / 'runtime/analysis/additional_input_hashes.json')}
    for path, digest in deps.items():
        assert sha(path) == digest, path
    for path, digest in read(HERE / 'original_baseline_readback.json')['original14financial_files_exact'].items():
        assert sha(path) == digest, path
    snapshot = HERE / 'runtime/analysis/sdm/strategy_store.snapshot.sqlite'
    assert sha(snapshot) == read(HERE / 'actual_store_readback.json')['snapshot_sha256']
    with closing(sqlite3.connect(snapshot.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled' AND decay_horizon=252").fetchone()[0] == 1
    excluded = {'evidence_manifest.json', 'strategy_store.db', 'strategy_store.db-wal', 'strategy_store.db-shm'}
    files = {str(path.relative_to(HERE)): sha(path) for path in HERE.rglob('*')
             if path.is_file() and '__pycache__' not in path.parts and path.name not in excluded}
    save(destination, dict(sealed_at=datetime.now(timezone.utc).isoformat(), files=files, dependencies=deps,
        native_FA_calls=3, new_Registry_research_definitions=1, new_accepted_stock_alphas=0,
        native_accounts=0, actual_initial_benches=0, isolated_SQLite_artifacts_disabled=1,
        snapshot_sha256=sha(snapshot), financial_rules_retuned=False, goal_complete=False,
        independent_oos=False, production_eligible=False))
    for relative, digest in files.items():
        assert sha(HERE / relative) == digest, relative
    print('SEALED_MEDIUM_REVERSAL', len(files), sha(destination), flush=True)


if __name__ == '__main__':
    main()
