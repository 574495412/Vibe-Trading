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
    assert read(HERE / 'audit_process_receipt.json')['actual_exit_code'] == 0
    verification = read(HERE / 'verification.json')
    assert verification['verified_clocks'] == 274 and verification['unplaced_clocks'] == 0
    files = {str(p): sha(p) for p in sorted(HERE.rglob('*'))
             if p.is_file() and '__pycache__' not in p.parts
             and p.name not in {'evidence_manifest.json', 'seal.json'}}
    save('evidence_manifest.json', dict(sealed_at=datetime.now(timezone.utc).isoformat(),
         files=files, logical_bytes=sum(Path(p).stat().st_size for p in files), goal_complete=False))
    for path, digest in files.items():
        assert sha(path) == digest, path
    save('seal.json', dict(status='sealed_and_read_back', files=len(files),
         manifest_sha256=sha(HERE / 'evidence_manifest.json'), goal_complete=False))
    print('SEALED_CLOCK_COHORT', len(files), sha(HERE / 'evidence_manifest.json'))


if __name__ == '__main__':
    main()
