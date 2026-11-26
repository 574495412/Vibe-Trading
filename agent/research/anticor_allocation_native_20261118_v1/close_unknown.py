"""Close native bookkeeping while preserving failed Anticor returns as UNKNOWN."""
import json,os,sqlite3
from pathlib import Path
from common import HERE,read,save,sha

def main():
 result=read(HERE/'native_results.json');p=read(HERE/'protocol.json');out=HERE/'runtime/accounts'
 assert result['attempts']==4 and result['completed_accounts']==result['actual_initial_benches']==2
 os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'))
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.hypothesis_tool import UpdateHypothesisTool
 receipts=[]
 for r in result['accounts']:
  run=Path(r['run_dir']);response=read(run/'backtest_tool_receipt.json');state=read(run/'state.json')['status']
  if r['policy']=='baseline':
   assert r['complete'] and state=='success' and response['bench_record']['status']=='recorded'
   status='rejected';note='Original baseline preserved,exactfinancialhashes;50/25goal notmet. Not a newalpha rejection.'
   for name,d in p['original_financial_hashes'][r['cost']].items():assert sha(run/name)==d
  else:
   assert not r['complete'] and state=='failed' and response['status']!='ok'
   assert 'UNKNOWN_ANTICOR_NEGATIVE_TERMINAL_WEIGHT' in response['stderr']
   assert response['bench_record']['status']=='skipped' and not (run/'artifacts/equity.csv').exists()
   assert r['calendar_cagr'] is r['max_drawdown'] is None and r['actual_initial_benches']==0
   status='testing';note='UNKNOWN: native strict negative-terminal-weight guard stopped account;no complete NAV/bench/economic verdict. Preserve original arithmetic and failure. New separate v2 may repair mathematically-equivalent numeric representation without economic retuning;not an independent alpha.'
  q=json.loads(UpdateHypothesisTool().execute(hypothesis_id=r['hypothesis_id'],status=status,invalidation_notes=note))
  assert q['status']=='ok';receipts.append(q)
 for group in ['owners','inputs','risk_inputs']:
  for f,d in read(HERE/'implementation_freeze.json')[group].items():assert sha(f)==d
 for f,d in p['original14financial_files_exact'].items():assert sha(f)==d
 snapshot=HERE/'strategy_store_closed.sqlite';assert not snapshot.exists()
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
  assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
  assert db.execute('select count(*) from artifacts').fetchone()[0]==4
  assert db.execute("select count(*) from artifacts where status='disabled'").fetchone()[0]==4
  assert db.execute('select count(*) from bench_history').fetchone()[0]==2
  with sqlite3.connect(snapshot) as target:db.backup(target)
 save(HERE/'hypothesis_closure_receipts.json',receipts)
 save(HERE/'native_verification.json',dict(status='verified_two_complete_baselines_two_UNKNOWN_Anticor',actual_attempts=4,completed_accounts=2,actual_initial_benches=2,disabled_artifacts=4,baseline_hypotheses_rejected_for_goal=2,unknown_hypotheses_testing=2,original_financial_files_exact=14,snapshot_sha256=sha(snapshot),goal_complete=False))
 print('V1_UNKNOWN_BOOKKEEPING_VERIFIED',flush=True)
if __name__=='__main__':main()
