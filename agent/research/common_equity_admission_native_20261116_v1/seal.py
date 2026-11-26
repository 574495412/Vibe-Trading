"""Seal closed native input evidence;stdout must be outside this directory."""
from datetime import datetime,timezone
from common import HERE,read,save,sha

def main():
 dst=HERE/'evidence_manifest.json';assert not dst.exists();r=read(HERE/'results.json');f=read(HERE/'implementation_freeze.json')
 assert r['new_Registry_definitions']==r['new_FA_calls']==r['native_accounts']==r['actual_benches']==0 and not r['goal_complete']
 deps={**f['owner_hashes'],**f['input_hashes']}
 for p,d in deps.items():assert sha(p)==d,p
 for p,d in read(HERE/'original_baseline_readback.json')['original14financial_files_exact'].items():assert sha(p)==d,p
 files={str(p.relative_to(HERE)):sha(p)for p in HERE.rglob('*')if p.is_file()and'__pycache__'not in p.parts and p!=dst}
 save(dst,dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,dependencies=deps,native_input_states=20790,
  known_common_equity=5709,known_gross_debt_proceeds=9040,original_debt_candidate_still_input_insufficient=True,
  new_FA=0,new_accounts=0,actual_benches=0,financial_rules_retuned=False,goal_complete=False))
 for p,d in files.items():assert sha(HERE/p)==d,p
 print('SEALED_COMMON_INPUTS',len(files),sha(dst),flush=True)
if __name__=='__main__':main()
