"""Seal closed evidence after consistent native SQLite backup;stdout external."""
from contextlib import closing
from datetime import datetime,timezone
import sqlite3,subprocess
from common import HERE,ROOT,read,save,sha


def main():
    destination=HERE/'evidence_manifest.json';assert not destination.exists()
    r=read(HERE/'results.json');assert r['native_attempts']==4 and not r['goal_complete']
    assert r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==len(r['accounts'])
    assert len(r['accounts'])+len(r['unknown_accounts'])==4 and r['isolated_artifacts_disabled']==4
    assert len(r['matched_baseline_checks'])==2
    for p,d in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==d,p
    for p,d in read(HERE/'test_receipt.json')['source_hashes'].items():assert sha(p)==d,p
    for rec in read(HERE/'source_receipts.json'):
        assert sha(rec['path'])==rec['sha256']
        if rec.get('new_HTTP'):assert rec['status']==200
    fix=read(HERE/'implementation_integration_fix_v2.json')
    assert sha(HERE/'run_native_v2.py')==fix['new_run_script_sha256'] and sha(HERE/'evaluate_v2.py')==fix['new_evaluator_sha256']
    assert not list((HERE/'runtime/accounts_v1').glob('accounts.json'))
    out=HERE/'runtime/accounts_v2';snapshot=out/'strategy_store.snapshot.sqlite';assert not snapshot.exists()
    with closing(sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True))as source:
        with closing(sqlite3.connect(snapshot))as target:
            source.backup(target);target.commit();assert target.execute('PRAGMA journal_mode=DELETE').fetchone()[0]=='delete'
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        assert db.execute('SELECT count(*) FROM bench_history').fetchone()[0]==r['actual_initial_bench_rows']
        assert db.execute("SELECT count(*) FROM artifacts WHERE status='disabled'").fetchone()[0]==4
    prep=read(HERE/'runtime/inputs_recent/prepared.json')
    for p,d in prep['source_and_input_hashes'].items():assert sha(p)==d,p
    for p,d in read(HERE/'original_baseline_readback.json')['original14financial_files_exact'].items():assert sha(p)==d,p
    excluded={'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm','evidence_manifest.json'}
    files=[p for p in HERE.rglob('*')if p.is_file()and'__pycache__'not in p.parts and'matplotlib'not in p.parts and p.name not in excluded]
    digests={};cache={};physical=logical=0
    for p in sorted(files):
        stat=p.stat();key=(stat.st_dev,stat.st_ino);logical+=stat.st_size
        if key not in cache:cache[key]=sha(p);physical+=stat.st_blocks*512
        digests[str(p)]=cache[key]
    assert physical<=read(HERE/'protocol.json')['storage']['maximum_allocated_unique_inode_bytes']
    save(destination,dict(sealed_at=datetime.now(timezone.utc).isoformat(),
        repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        files=digests,owner_hashes=read(out/'batch_manifest.json')['source_hashes'],prepared_dependencies=prep['source_and_input_hashes'],
        snapshot_sha256=sha(snapshot),snapshot_journal_mode='delete',logical_bytes=logical,allocated_unique_inode_bytes=physical,
        native_attempts=4,actual_initial_benches=r['actual_initial_bench_rows'],new_Registry_factors=0,new_FA_calls=0,
        failed_hypotheses_retained=True,financial_rules_retuned=False,goal_complete=False,production_eligible=False))
    print('SEALED_KELLY',len(files),sha(destination),flush=True)


if __name__=='__main__':main()
