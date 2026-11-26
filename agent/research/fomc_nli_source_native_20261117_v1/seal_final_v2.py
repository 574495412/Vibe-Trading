"""Repair only active-log manifest custody; preserve the original manifest."""
from datetime import datetime,timezone
from pathlib import Path
from common import HERE,read,save,sha


def main():
    assert not(HERE/'evidence_manifest_v2.json').exists()
    old=read(HERE/'evidence_manifest.json')
    differences=[dict(path=p,old_sha256=s,current_sha256=sha(p))for p,s in old['files'].items()if sha(p)!=s]
    assert len(differences)==1 and differences[0]['path']==str(HERE/'seal_final.log')
    result=read(HERE/'results_final.json')
    assert not result['goal_complete']and result['started_native_accounts']==0 and result['actual_initial_benches']==0
    for path,digest in result['independent_state']['original14financial_files_exact'].items():assert sha(path)==digest,path
    save(HERE/'seal_log_custody_correction.json',dict(at=datetime.now(timezone.utc).isoformat(),
        original_manifest_sha256=sha(HERE/'evidence_manifest.json'),differences=differences,
        reason='Original manifest captured its own still-open redirected log before final print;all other evidence exact',
        financial_rules_or_results_changed=False,original_manifest_preserved=True,
        current_manifest='evidence_manifest_v2.json',active_logs_excluded=['seal_final_v2.log']))
    files={str(p):sha(p)for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts
        and p.name!='seal_final_v2.log'and not p.name.endswith(('-wal','-shm'))}
    files.update(result['independent_state']['original14financial_files_exact'])
    for row in read(HERE/'runtime/documents.json'):files[row['source_path']]=sha(row['source_path'])
    save(HERE/'evidence_manifest_v2.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        unique_files=len(files),native_accounts=0,actual_benches=0,original14financial_files_unchanged=True,
        current_manifest=True,prior_manifest_preserved=str(HERE/'evidence_manifest.json'),goal_complete=False))
    for path,digest in read(HERE/'evidence_manifest_v2.json')['files'].items():assert sha(path)==digest,path
    print('SEALED_V2',len(files),sha(HERE/'evidence_manifest_v2.json'),flush=True)


if __name__=='__main__':main()
