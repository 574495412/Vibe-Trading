"""Seal completed native evidence and current external dependencies."""
from pathlib import Path
import sqlite3

from common import HERE, read, save, sha


def main():
    assert not (HERE/'evidence_manifest.json').exists(), 'Keep sealed evidence immutable'
    result = read(HERE/'results.json')
    assert result['native_attempts'] == result['actual_successful_native_accounts'] == result['actual_initial_bench_rows'] == 10
    assert len(result['matched_baseline_checks']) == 4 and result['isolated_artifacts_disabled'] == 12
    assert result['selected_new_candidate'] is None and not result['goal_complete']
    assert read(HERE/'native_field_audit.json')['passed'] and read(HERE/'independent_verification.json')['passed']
    assert '13 passed' in (HERE/'tests_reconciled.log').read_text()
    assert 'All checks passed!' in (HERE/'lint.log').read_text()
    out = HERE/'runtime/accounts_v1'
    batch = read(out/'batch_manifest.json')
    for path, digest in batch['source_hashes'].items():
        assert sha(path) == digest, path
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro', uri=True) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0] == 10
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled' AND disabled_at IS NOT NULL").fetchone()[0] == 12
    save(HERE/'validation.json', dict(
        tests_passed=13, primary_native_module_lint_passed=True, actual_native_accounts=10,
        actual_sqlite_initial_benches=10, exact_original_control_paths=4,
        independent_input_check=read(HERE/'independent_verification.json'),
        native_loaded_field_check=read(HERE/'native_field_audit.json'),
        native_source_bytes_unchanged_since_batch=True, isolated_clones_disabled=12,
        old_frozen_failures_retained=True, current_batch_rejected=True, goal_complete=False,
    ))
    files = {}
    for path in sorted(HERE.rglob('*')):
        if (not path.is_file() or '__pycache__' in path.parts or path.suffix in {'.pyc', '.pyo'}
                or path.name in {'evidence_manifest.json'} or path.name.endswith(('-shm', '-wal'))):
            continue
        files[str(path)] = sha(path)
    dependencies = dict(read(HERE/'protocol.json')['inputs'])
    dependencies.update(batch['source_hashes'])
    for relative in ['agent/src/skills/factor-research/SKILL.md', 'agent/src/skills/strategy-dev-manager/SKILL.md',
                     'agent/tests/test_weekly_rotation.py', 'agent/tests/factors/test_core_registry.py', 'AGENTS.md']:
        path = HERE.parents[2]/relative
        dependencies[str(path)] = sha(path)
    for path, digest in dependencies.items():
        assert sha(path) == digest, path
    save(HERE/'evidence_manifest.json', dict(files=files, external_dependencies=dependencies,
                                           goal_complete=False, frozen_candidates_rejected=True))
    assert all(sha(p) == digest for p, digest in files.items())
    print('SEALED_WEEKLY_ROTATION', len(files), 'files', len(dependencies), 'dependencies;goal incomplete', flush=True)


if __name__ == '__main__':
    main()
