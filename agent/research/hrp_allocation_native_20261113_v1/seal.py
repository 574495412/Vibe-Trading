"""Pin reconciled evidence using a consistent SQLite backup, not mutable WAL."""
from datetime import datetime, timezone
import os
import sqlite3
import subprocess
from common import HERE, ROOT, read, save, sha


def main():
    destination=HERE/'evidence_manifest.json';assert not destination.exists()
    r=read(HERE/'results.json');assert r['native_attempts']==r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==4
    assert len(r['matched_baseline_checks'])==2 and len(r['funded_trace_checks'])==4
    assert r['isolated_artifacts_disabled']==4 and not r['selected_new_candidate'] and not r['goal_complete']
    for p,h in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    test=read(HERE/'test_receipt.json');assert test['passed']==24
    for p,h in test['source_hashes'].items():assert sha(ROOT/p)==h,p
    out=HERE/'runtime/accounts_v1';snapshot=out/'strategy_store.snapshot.sqlite';assert not snapshot.exists()
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as source:
        with sqlite3.connect(snapshot) as target:source.backup(target)
    with sqlite3.connect(snapshot.as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT count(*) FROM bench_history').fetchone()[0]==4
        assert db.execute("SELECT count(*) FROM artifacts WHERE status='disabled'").fetchone()[0]==4
    prep=read(HERE/'runtime/inputs_recent/prepared.json')
    for p,h in prep['source_and_input_hashes'].items():assert sha(p)==h,p
    files=[p for p in HERE.rglob('*') if p.is_file() and p!=destination and '__pycache__' not in p.parts
           and 'matplotlib' not in p.parts and p.name not in {'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm'}]
    digests={};cache={};physical=0;logical=0
    for p in sorted(files):
        stat=p.stat();key=(stat.st_dev,stat.st_ino);logical+=stat.st_size
        if key not in cache:cache[key]=sha(p);physical+=stat.st_blocks*512
        digests[str(p)]=cache[key]
    assert physical<=read(HERE/'protocol.json')['storage']['maximum_allocated_unique_inode_bytes']
    save(destination,dict(sealed_at=datetime.now(timezone.utc).isoformat(),repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
         local_project_version='0.1.18 plus explicitly local input/SignalEngine integration',files=digests,
         owner_hashes=read(out/'batch_manifest.json')['source_hashes'],prepared_dependencies=prep['source_and_input_hashes'],
         snapshot_sha256=sha(snapshot),logical_bytes=logical,allocated_unique_inode_bytes=physical,
         native_accounts=4,actual_initial_benches=4,isolated_artifacts_disabled=4,new_factor_analysis_calls=0,
         failed_economic_hypothesis_retained=True,financial_rules_retuned=False,goal_complete=False,production_eligible=False))
    print('SEALED_HRP_REJECTION',len(files),logical,physical,flush=True)


if __name__=='__main__':main()
