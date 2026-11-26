from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
HERE=Path(__file__).resolve().parent
def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
def main():
 assert not(HERE/'evidence_manifest.json').exists()
 assert read(HERE/'audit_process_receipt.json')['actual_exit_code']==0
 value=read(HERE/'verification.json');assert value['actual_factor_analysis_calls']==0 and value['new_accounts']==0 and value['actual_bench_rows']==0
 for path,digest in {**read(HERE/'implementation_freeze_v2.json')['owner_hashes'],**read(HERE/'implementation_freeze_v2.json')['input_hashes'],**read(HERE/'runtime_v2/source_dependencies.json')}.items():assert sha(path)==digest,path
 files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and p.name not in ['evidence_manifest.json','seal.json','strategy_store.db']and not p.name.endswith(('-wal','-shm'))}
 save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),sqlite_custody='Stable snapshot included;live DB/WAL/SHM excluded',goal_complete=False))
 for path,digest in files.items():assert sha(path)==digest,path
 save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False));print('SEALED_INPUT_REJECTION',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
