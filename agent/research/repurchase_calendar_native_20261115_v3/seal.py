from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
HERE=Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'evidence_manifest.json').exists()
 assert read(HERE/'audit_v4_process_receipt.json')['actual_exit_code']==0
 verification=read(HERE/'verification.json');assert verification['actual_new_benches']==2 and all(not r['target_met']for r in verification['cases'])
 assert read(HERE/'lifecycle_readback.json')['actual_successful_links']==2
 for path,digest in read(HERE/'account_implementation_freeze.json')['files'].items():assert sha(path)==digest,path
 save('completion.json',dict(status='frozen_source_strategy_rejected_after_two_complete_native_accounts',actual_new_accounts=2,actual_new_benches=2,closed_campaigns=[124,123],source_reviews_consumed=10,positive_notices_unchanged=250,remaining_uncertain_updates=5941,new_Registry_definitions=0,new_factor_analysis_calls=0,baseline_preserved=True,orders=0,services_changed=False,goal_complete=False))
 files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and p.name not in ['evidence_manifest.json','seal.json','strategy_store.db']and not p.name.endswith(('-wal','-shm'))}
 save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),sqlite_custody='Stable backup included;live database/WAL/SHM excluded',goal_complete=False))
 for path,digest in files.items():assert sha(path)==digest,path
 save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False));print('SEALED_REJECT',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
