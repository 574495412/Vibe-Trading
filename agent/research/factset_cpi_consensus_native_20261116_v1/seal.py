"""Close evidence only; stdout must be outside the sealed directory."""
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
    result, audit = read(HERE / 'results.json'), read(HERE / 'verification.json')
    assert result['admitted_surprise_rows'] == audit['independent_source_rows_verified'] == 12
    assert result['source_admitted_documents'] == result['raw_bls_documents_reparsed'] == 6
    assert result['boundary_scenarios'] == result['mutation_comparisons'] == result['truncation_comparisons'] == 24
    assert result['new_accounts'] == result['new_benches'] == result['new_factor_analysis_calls'] == 0
    assert audit['original_financial_files_unchanged'] == 14
    assert not result['goal_complete'] and result['calendar_cagr'] is None
    assert '61 passed' in (HERE / 'tests.log').read_text()
    expected = dict(read(HERE / 'protocol.json')['old_input_manifest'])
    for name in ['implementation_freeze.json', 'implementation_freeze_v2.json',
                 'independent_layout_correction.json', 'independent_table_scope_correction.json']:
        expected.update(read(HERE / name)['files'])
    expected.update(read(HERE / 'audit_dtype_correction.json')['preserved'])
    old = AGENT / 'research/vix_term_structure_native_20261115_v1/original_baseline_readback.json'
    expected[str(old)] = sha(old)
    expected.update(read(old)['original14financial_files_exact'])
    for receipt in read(HERE / 'runtime_v2/reused_bls_receipts.json').values():
        expected[receipt['path']] = receipt['sha256']
    baseline = AGENT / 'research/us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv'
    expected[str(baseline)] = '23964239438e721dccc3dc580ea4c578afc802e7ffc95263a65edccef2c88f71'
    for path, digest in expected.items():
        assert sha(path) == digest, path
    dependencies = [AGENT / 'src/skills/factor-research/SKILL.md',
                    AGENT / 'src/skills/strategy-dev-manager/SKILL.md',
                    AGENT / 'research/bls_macro_state_repair_native_20261112_v1/capture_progress.json']
    for path in dependencies:
        expected[str(path)] = sha(path)
    for path in sorted(HERE.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            expected[str(path)] = sha(path)
    record = dict(sealed_at=datetime.now(timezone.utc).isoformat(), files=expected,
        unique_files=len(expected), new_accounts=0, new_benches=0, goal_complete=False)
    with (HERE / 'evidence_manifest.json').open('x') as stream:
        json.dump(record, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write('\n')
    for path, digest in read(HERE / 'evidence_manifest.json')['files'].items():
        assert sha(path) == digest, path
    print(json.dumps(dict(files=len(expected), manifest_sha256=sha(HERE / 'evidence_manifest.json'),
                         all_closed_hashes_verified=True), indent=2))


if __name__ == '__main__':
    main()
