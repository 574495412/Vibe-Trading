"""Close the rejected predictive study without manufacturing funded accounts."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from common import HERE, ROOT, read, save, sha


def main():
    manifest = HERE / 'evidence_manifest.json'
    assert not manifest.exists()
    dependencies = {}

    def check_files(files):
        for path, digest in files.items():
            path = str(Path(path).resolve())
            assert sha(path) == digest, path
            if path in dependencies:
                assert dependencies[path] == digest, path
            dependencies[path] = digest

    for name in ('implementation_freeze.json', 'screen_freeze.json'):
        check_files(read(HERE / name)['files'])
    check_files(read(HERE / 'runtime/source_dependencies.json'))
    custody = read(HERE / 'annual_proof_custody.json')
    assert custody['closed_files_verified'] == len(custody['files']) == 597
    check_files(custody['files'])
    protocol = read(HERE / 'protocol.json')
    check_files({v['path']: v['sha256'] for v in protocol['input_hashes'].values()})
    check_files(read(HERE.parent / 'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact'])

    result = read(HERE / 'results.json')
    diagnostic = read(HERE / 'independent_diagnostic_verification.json')
    inputs = read(HERE / 'independent_input_verification.json')
    assert result['status'] == 'native_predictive_gate_rejected'
    assert result['actual_native_FA_calls'] == len(diagnostic['summaries']) == 9
    assert result['input_coverage_gate'] and result['deduplication_gate']
    assert not result['predictive_gate'] and not result['goal_complete']
    assert result['new_native_accounts'] == result['new_actual_benches'] == 0
    assert result['calendar_cagr'] is result['max_drawdown'] is None
    assert inputs['factor_cells_checked'] == 20790
    assert inputs['raw_factor_values_and_missingness_exact']
    assert diagnostic['compounded_price_label_cells'] == 19201
    assert diagnostic['independent_scipy_IC_rows'] == 204
    assert diagnostic['diagnostic_group_index_cells'] == 1020
    assert '45 passed' in (HERE / 'tests.log').read_text()
    snapshot = Path(diagnostic['snapshot'])
    assert sha(snapshot) == diagnostic['snapshot_sha256'] == result['snapshot_sha256']
    with closing(sqlite3.connect(snapshot.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0] == 0
        assert db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0] == 1
    for relative in (
        'agent/backtest/loaders/sec_tax_change.md',
        'agent/src/skills/factor-research/SKILL.md',
        'agent/src/skills/strategy-dev-manager/SKILL.md',
    ):
        path = ROOT / relative
        check_files({str(path): sha(path)})
    files = {
        str(p.resolve()): sha(p)
        for p in HERE.rglob('*')
        if p.is_file() and '__pycache__' not in p.parts
        and p.suffix != '.tmp' and not p.name.endswith(('-wal', '-shm'))
    }
    files.update(dependencies)
    save(manifest, dict(
        sealed_at=datetime.now(timezone.utc).isoformat(),
        files=files, unique_files=len(files), actual_native_FA_calls=9,
        native_accounts=0, actual_benches=0, isolated_disabled_factors=1,
        original14financial_files_unchanged=True, goal_complete=False,
    ))
    for path, digest in read(manifest)['files'].items():
        assert sha(path) == digest, path
    print('SEALED', len(files), 'files', sha(manifest))


if __name__ == '__main__':
    main()
