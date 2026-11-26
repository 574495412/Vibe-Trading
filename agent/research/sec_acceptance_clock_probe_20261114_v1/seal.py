from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def save(name, value):
    (HERE / name).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def main():
    assert not (HERE / 'evidence_manifest.json').exists()
    for name in ['process_receipt.json', 'checks_process_receipt.json',
                 'native_verification_process_receipt.json']:
        assert read(HERE / name)['actual_exit_code'] == 0
    for path, digest in read(HERE / 'native_implementation_freeze.json')['files'].items():
        assert sha(path) == digest, path
    verified = read(HERE / 'native_verification.json')
    assert verified['native_clock_recoveries'] == 3 and verified['new_accounts'] == 0
    save('completion.json', dict(status='bounded_native_source_clock_probe_complete',
         new_HTTP=3, HTTP_200=3, original_clocks_verified=3,
         full_cohort_recovered=False, final_tests_passed=116, new_tests=17,
         legacy_real_headers_exact=20, original_source_records_modified=0,
         new_accounts=0, new_benches=0, original_strategy_result='UNKNOWN',
         orders=0, services_changed=False, goal_complete=False))
    files = {str(p): sha(p) for p in sorted(HERE.rglob('*'))
             if p.is_file() and '__pycache__' not in p.parts
             and p.name not in {'evidence_manifest.json', 'seal.json'}}
    save('evidence_manifest.json', dict(sealed_at=datetime.now(timezone.utc).isoformat(),
         files=files, logical_bytes=sum(Path(p).stat().st_size for p in files), goal_complete=False))
    for path, digest in files.items():
        assert sha(path) == digest, path
    save('seal.json', dict(status='sealed_and_read_back', files=len(files),
         manifest_sha256=sha(HERE / 'evidence_manifest.json'), goal_complete=False))
    print('SEALED_CLOCK_PROBE', len(files), sha(HERE / 'evidence_manifest.json'))


if __name__ == '__main__':
    main()
