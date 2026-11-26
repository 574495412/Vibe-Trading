"""Seal actual account evidence with a consistent read-only SQLite backup."""
from datetime import datetime, timezone
import sqlite3
import subprocess
from common import HERE, ROOT, read, save, sha


def main():
    destination = HERE/'evidence_manifest.json'
    assert not destination.exists()
    result = read(HERE/'results.json')
    assert result['native_attempts'] == 6
    assert result['actual_successful_native_accounts'] == result['actual_initial_bench_rows']
    assert len(result['accounts'])+len(result['unknown_accounts']) == 6
    assert len(result['matched_baseline_checks']) == 2
    assert len(result['funded_trace_checks']) == result['actual_successful_native_accounts']
    assert result['isolated_artifacts_disabled'] == 6 and not result['goal_complete']
    for p,h in read(HERE/'implementation_freeze.json')['owner_hashes'].items():
        assert sha(p) == h, p
    test = read(HERE/'test_receipt.json')
    assert test['passed'] == 37
    for p,h in test['source_hashes'].items():
        assert sha(ROOT/p) == h, p
    out = HERE/'runtime/accounts_v1'
    snapshot = out/'strategy_store.snapshot.sqlite'
    assert not snapshot.exists()
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as source:
        with sqlite3.connect(snapshot) as target:
            source.backup(target)
    with sqlite3.connect(snapshot.as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT count(*) FROM bench_history').fetchone()[0] == result['actual_initial_bench_rows']
        assert db.execute("SELECT count(*) FROM artifacts WHERE status='disabled'").fetchone()[0] == 6
    prep = read(HERE/'runtime/inputs_recent/prepared.json')
    for p,h in prep['source_and_input_hashes'].items():
        assert sha(p) == h,p
    for p,h in read(HERE/'original_baseline_readback.json')['original14financial_files_exact'].items():
        assert sha(p) == h,p
    files = [p for p in HERE.rglob('*') if p.is_file() and p!=destination and '__pycache__' not in p.parts
        and 'matplotlib' not in p.parts and p.name not in {'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm'}]
    digests = {}; cache = {}; physical = 0; logical = 0
    for p in sorted(files):
        stat=p.stat();key=(stat.st_dev,stat.st_ino);logical+=stat.st_size
        if key not in cache:
            cache[key]=sha(p);physical+=stat.st_blocks*512
        digests[str(p)]=cache[key]
    assert physical <= read(HERE/'protocol.json')['storage']['maximum_allocated_unique_inode_bytes']
    save(destination,dict(sealed_at=datetime.now(timezone.utc).isoformat(),
        repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        local_project_version='0.1.18 plus explicitly local native efficient-frontier extension',
        files=digests, owner_hashes=read(out/'batch_manifest.json')['source_hashes'],
        prepared_dependencies=prep['source_and_input_hashes'], snapshot_sha256=sha(snapshot),
        logical_bytes=logical,allocated_unique_inode_bytes=physical,native_attempts=6,
        actual_initial_benches=result['actual_initial_bench_rows'], isolated_artifacts_disabled=6,
        new_factor_analysis_calls=0, financial_rules_retuned=False, failed_hypotheses_retained=True,
        goal_complete=False, production_eligible=False, independent_oos=False))
    print('SEALED_FRONTIER',len(files),logical,physical,flush=True)


if __name__=='__main__':
    main()
