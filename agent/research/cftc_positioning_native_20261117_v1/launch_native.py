"""Require independently checked source/state admission before native accounts."""
from datetime import datetime,timezone
import os,subprocess
from common import HERE,ROOT,read,save,sha

def main():
 assert not(HERE/'account_admission.json').exists()
 verification=read(HERE/'independent_input_verification.json')
 assert read(HERE/'input_admission.json')['passed']
 assert verification['monthly_states']==42 and verification['native_functions_called']==0
 assert verification['source_weekly_observations']==243 and verification['postponement_bindings']==24
 assert verification['known_states']==39 and verification['hot_states']==35 and verification['cool_states']==4
 for path,digest in verification['original14financial_files_exact'].items():assert sha(path)==digest,path
 paths=[HERE/name for name in ['protocol.json','runtime/inputs_recent/prepared.json',
  'runtime/inputs_recent/budget_schedule.csv','independent_input_verification.json','verify_inputs.py',
  'input_admission.json','run_native.py','signal_engine.py','launch_native.py']]
 save(HERE/'account_admission.json',dict(at=datetime.now(timezone.utc).isoformat(),
  independently_verified_input_gate=True,before_first_funded_account=True,
  files={str(p):sha(p)for p in paths},planned_accounts=4,orders=0))
 command=[str(ROOT/'.venv/bin/python'),str(HERE/'run_native.py'),'--prepared','inputs_recent',
  '--batch','accounts_v1','--markets','US']
 env=dict(os.environ,PYTHONPATH=str(ROOT/'agent'))
 result=subprocess.run(command,cwd=ROOT,env=env,check=False)
 save(HERE/'native_process_result.json',dict(returncode=result.returncode,status='terminal',command=command))
 raise SystemExit(result.returncode)

if __name__=='__main__':main()
