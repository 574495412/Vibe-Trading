"""Run after all writers exit; mutable SQLite working files are not sealed."""
from datetime import datetime,timezone
from pathlib import Path
from common import HERE,read,save,sha

def main():
    assert not (HERE/'evidence_manifest.json').exists()
    f=read(HERE/'implementation_freeze.json');s=read(HERE/'final_status.json')
    assert s['complete_accounts']==s['actual_initial_benches']==6
    for group in ['owner_hashes','input_hashes']:
        for name,digest in f[group].items(): assert sha(name)==digest,name
    correction=read(HERE/'audit_correction.json')
    for kind in ['old','new']: assert sha(correction[kind+'_auditor'])==correction[kind+'_sha256']
    deps={**f['owner_hashes'],**f['input_hashes']}
    deps[correction['new_auditor']]=correction['new_sha256']
    excluded={'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm','evidence_manifest.json'}
    files={str(p.relative_to(HERE)):sha(p)for p in HERE.rglob('*')if p.is_file()
        and '__pycache__'not in p.parts and p.name not in excluded}
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        dependencies=deps,complete_accounts=6,actual_initial_benches=6,new_fits=0,new_FA=0,
        prior_UNKNOWN_retained=2,goal_complete=False))
    for name,digest in files.items(): assert sha(HERE/name)==digest,name
    print('SEALED_PARA_EXECUTION_COMPLETION',len(files),sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
