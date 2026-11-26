"""Seal closed factor evidence;redirect stdout outside the evidence directory."""
from contextlib import closing
from datetime import datetime,timezone
import sqlite3
from common import HERE,read,save,sha


def main():
    destination=HERE/'evidence_manifest.json';assert not destination.exists()
    r=read(HERE/'results.json');f=read(HERE/'implementation_freeze.json')
    assert r['actual_native_FA_calls']==6 and r['actual_native_accounts']==r['actual_initial_benches']==0
    assert r['new_Registry_research_definitions']==2 and r['new_accepted_stock_alphas']==0 and not r['goal_complete']
    deps={**f['owner_hashes'],**f['input_hashes']}
    for p,d in deps.items():assert sha(p)==d,p
    for p,d in read(HERE/'original_baseline_readback.json')['original14financial_files_exact'].items():assert sha(p)==d,p
    snapshot=HERE/'runtime/sdm/strategy_store.snapshot.sqlite';assert sha(snapshot)==read(HERE/'actual_store_readback.json')['snapshot_sha256']
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0]==2
    excluded={'evidence_manifest.json','strategy_store.db','strategy_store.db-wal','strategy_store.db-shm'}
    files={str(p.relative_to(HERE)):sha(p)for p in HERE.rglob('*')if p.is_file()and'__pycache__'not in p.parts and p.name not in excluded}
    save(destination,dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,dependencies=deps,
        native_FA_calls=6,new_Registry_research_definitions=2,new_accepted_stock_alphas=0,
        native_accounts=0,actual_initial_benches=0,isolated_SQLite_artifacts_disabled=2,snapshot_sha256=sha(snapshot),
        financial_rules_retuned=False,goal_complete=False,independent_oos=False,production_eligible=False))
    for p,d in files.items():assert sha(HERE/p)==d,p
    print('SEALED_SIZE_PRICE',len(files),sha(destination),flush=True)


if __name__=='__main__':main()
