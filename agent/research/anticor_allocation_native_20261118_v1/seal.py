"""Seal only after all report subprocess receipts are terminal and immutable."""
from datetime import datetime, timezone
from pathlib import Path
from common import HERE, read, save, sha

def main():
    assert not (HERE / 'evidence_manifest.json').exists()
    p = read(HERE / 'protocol.json')
    assert read(HERE / 'results.json')['status'] == 'closed_native_numeric_failure_UNKNOWN_returns'
    assert read(HERE / 'process_receipts.json')['report_unknown']['actual_exit_code'] == 0
    for group in ['owners', 'inputs', 'risk_inputs']:
        for file, digest in read(HERE / 'implementation_freeze.json')[group].items():
            assert sha(file) == digest, file
    for file, digest in p['original14financial_files_exact'].items():
        assert sha(file) == digest
    files = {}
    allocated = {}
    for file in sorted(HERE.rglob('*')):
        if not file.is_file() or '__pycache__' in file.parts or file.name == 'evidence_manifest.json':
            continue
        if file.name.endswith(('.sqlite-wal', '.sqlite-shm', '.db-wal', '.db-shm')):
            continue
        stat = file.stat()
        files[str(file.relative_to(HERE))] = dict(sha256=sha(file), bytes=stat.st_size)
        allocated[(stat.st_dev, stat.st_ino)] = stat.st_blocks * 512
    old_inodes = set()
    for run in p['baseline_runs'].values():
        for file in (Path(run) / 'artifacts').glob('ohlcv_*.csv'):
            stat = file.stat()
            old_inodes.add((stat.st_dev, stat.st_ino))
    logical = sum(r['bytes'] for r in files.values())
    new_allocated = sum(n for inode, n in allocated.items() if inode not in old_inodes)
    assert logical <= p['resources']['maximum_logical_study_bytes']
    assert new_allocated <= p['resources']['maximum_new_allocated_bytes']
    manifest = dict(sealed_at=datetime.now(timezone.utc).isoformat(), files=files,
        file_count=len(files), logical_bytes=logical, allocated_unique_bytes=sum(allocated.values()),
        new_allocated_excluding_existing_quote_inodes=new_allocated,
        exclusions='__pycache__,selfmanifest,SQLiteWAL/SHM temporary files;stable actualSQLite backup included',
        no_account_or_owner_mutation=True, goal_complete=False)
    save(HERE / 'evidence_manifest.json', manifest)
    print('ANTICOR_EVIDENCE_SEALED', len(files), sha(HERE / 'evidence_manifest.json'), flush=True)

if __name__ == '__main__':
    main()
