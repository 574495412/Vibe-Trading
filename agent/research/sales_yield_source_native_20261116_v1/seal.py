"""Seal closed-file evidence;send stdout outside this directory."""
from datetime import datetime,timezone
import sqlite3
from common import HERE,read,save,sha


def main():
    destination=HERE/'evidence_manifest.json';assert not destination.exists()
    r=read(HERE/'results.json');f=read(HERE/'implementation_freeze.json')
    assert r['native_accounts']==r['actual_initial_benches']==0 and r['actual_factor_analysis_calls']==3
    assert r['new_accepted_stock_alphas']==0 and not r['goal_complete']and not r['primary_rules_retuned']
    dependencies={**f['owner_hashes'],**f['input_hashes'],**read(HERE/'runtime/analysis/additional_input_hashes.json')}
    for p,d in dependencies.items():assert sha(p)==d,p
    for p,d in read(HERE/'original_baseline_readback.json')['original14financial_files_exact'].items():assert sha(p)==d,p
    snapshot=HERE/'runtime/analysis/sdm/strategy_store.snapshot.sqlite';assert sha(snapshot)==r['SQLite_snapshot_sha256']
    with sqlite3.connect(snapshot.as_uri()+'?mode=ro',uri=True)as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled' AND decay_horizon=21").fetchone()[0]==1
    excluded={'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm','evidence_manifest.json'}
    files={str(p.relative_to(HERE)):sha(p)for p in HERE.rglob('*')if p.is_file()and'__pycache__'not in p.parts and p.name not in excluded}
    save(destination,dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,dependencies=dependencies,
        native_FA_calls=3,new_Registry_research_definitions=1,new_accepted_stock_alphas=0,native_accounts=0,
        actual_bench_rows=0,snapshot_sha256=sha(snapshot),primary_rules_retuned=False,registration_metadata_correction=True,
        independent_oos=False,goal_complete=False,production_eligible=False))
    for p,d in files.items():assert sha(HERE/p)==d,p
    print('SEALED_SALES_YIELD',len(files),sha(destination),flush=True)


if __name__=='__main__':main()
