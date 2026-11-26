"""Seal stable evidence only after native preparation and auditing terminate."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    assert not(HERE/'evidence_manifest.json').exists()
    f=read(HERE/'implementation_freeze.json');a=read(HERE/'independent_verification.json');s=read(HERE/'final_status.json')
    assert s['actual_factor_analysis_calls']==3 and s['native_accounts']==s['actual_initial_benches']==0
    deps={**f['owner_hashes'],**f['input_hashes'],**read(HERE/'runtime/analysis/additional_input_hashes.json')}
    correction=read(HERE/'audit_correction.json');deps[correction['new_auditor']]=correction['new_sha256']
    for name,digest in deps.items():assert sha(name)==digest,name
    assert a['actual_SQLite_status']=='disabled' and a['actual_IC_rows']==84 and a['actual_group_NAV_points']==420
    excluded={'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm','evidence_manifest.json'}
    files={str(p.relative_to(HERE)):sha(p)for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts and p.name not in excluded}
    manifest=dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,dependencies=deps,
        actual_factor_analysis_calls=3,new_research_definitions=1,new_accepted_alphas=0,native_accounts=0,
        actual_benches=0,goal_complete=False)
    (HERE/'evidence_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for name,digest in files.items():assert sha(HERE/name)==digest,name
    print('SEALED_SALES_INVENTORY_REJECTION',len(files),sha(HERE/'evidence_manifest.json'),flush=True)
if __name__=='__main__':main()
