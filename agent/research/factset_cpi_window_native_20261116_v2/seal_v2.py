"""Seal completed native input rejection and all preserved corrections."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGENT = HERE.parents[1]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    assert not (HERE / 'evidence_manifest.json').exists()
    result, verified = read(HERE / 'results_v4.json'), read(HERE / 'verification.json')
    assert result['forecasts'] == result['admitted_surprise_rows'] == verified['independent_source_rows'] == 54
    assert result['input_counts'] == verified['independent_core_states'] == dict(known_decisions=27, hot=7, cool=20, unknown_decisions=15)
    assert not result['account_admission'] and result['new_accounts'] == result['new_benches'] == 0
    assert result['calendar_cagr'] is None and result['max_drawdown'] is None and not result['goal_complete']
    assert not list(HERE.rglob('*.db')) and not (HERE / 'runtime/accounts').exists()
    assert '65 passed' in (HERE / 'tests_layout_v2.log').read_text()
    # Old frozen owners remain reproducible through exact separately kept bytes.
    old = HERE.parent / 'factset_cpi_consensus_native_20261116_v1'
    substitutions = read(HERE / 'previous_pilot_full_reproducibility_v2.json')['substitutions_for_legitimate_owner_extensions']
    for original, expected in read(old / 'evidence_manifest.json')['files'].items():
        actual = substitutions[original]['archived'] if original in substitutions else original
        assert sha(actual) == expected, original
    old_parser_owners = {'factset_cpi_preview.py', 'test_factset_cpi_preview.py'}
    for name in ['source_implementation_freeze.json', 'native_states_implementation_freeze.json']:
        for path, expected in read(HERE / name)['files'].items():
            archived = HERE / 'owner_before_layout_v2' / Path(path).name
            actual = archived if Path(path).name in old_parser_owners else path
            assert sha(actual) == expected, path
    for name in ['preparation_freeze_v4.json', 'layout_extension_v2_prestate.json',
                 'independent_empty_paragraph_correction.json', 'clock_comparability_audit.json',
                 'storage_resume_code_freeze.json']:
        for path, expected in read(HERE / name)['files'].items():
            assert sha(path) == expected, path
    for path, expected in read(HERE / 'storage_only_continuation_v3.json')['original_failure_preserved'].items():
        assert sha(path) == expected, path
    files = {str(path): sha(path) for path in HERE.rglob('*') if path.is_file() and '__pycache__' not in path.parts}
    dependencies = [AGENT / path for path in [
        'backtest/loaders/factset_cpi_preview.py', 'backtest/loaders/factset_cpi_preview.md',
        'backtest/loaders/macro_surprises.py', 'backtest/loaders/macro_surprises.md',
        'backtest/loaders/bls_releases.py', 'backtest/loaders/_http.py',
        'tests/test_factset_cpi_preview.py', 'tests/test_macro_surprises.py',
        'src/skills/factor-research/SKILL.md', 'src/skills/strategy-dev-manager/SKILL.md',
        'research/financial_factor_expansion_20261105_v1/formation.py',
        'research/financial_factor_expansion_20261105_v1/formation/decisions.json',
        'research/macro_surprise_admission_native_20261112_v1/runtime/initial_release_contract.csv',
        'research/us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv']]
    dependencies += [HERE.parents[2] / 'AGENTS.md', HERE.parents[2] / 'pyproject.toml', old / 'evidence_manifest.json']
    for receipt in read(HERE / 'preview_capture_results.json')['receipts']:
        record = receipt['receipt']
        assert sha(record['path']) == record['sha256']
        dependencies.append(Path(record['path']))
    for receipt in read(HERE / 'runtime_v4/reused_bls_receipts.json').values():
        assert sha(receipt['path']) == receipt['sha256']
        dependencies.append(Path(receipt['path']))
    for path, expected in read(HERE.parent / 'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact'].items():
        assert sha(path) == expected
        dependencies.append(Path(path))
    files.update({str(path): sha(path) for path in dependencies})
    record = dict(sealed_at=datetime.now(timezone.utc).isoformat(), files=files,
        unique_files=len(files), candidate_status='native_input_support_rejected',
        new_funded_accounts=0, new_actual_benches=0, broader_goal_complete=False)
    with (HERE / 'evidence_manifest.json').open('x') as stream:
        json.dump(record, stream, indent=2, ensure_ascii=False)
        stream.write('\n')
    for path, expected in read(HERE / 'evidence_manifest.json')['files'].items():
        assert sha(path) == expected, path
    print(json.dumps(dict(files=len(files), manifest_sha256=sha(HERE / 'evidence_manifest.json'),
                         all_closed_file_hashes_verified=True), indent=2))


if __name__ == '__main__':
    main()
