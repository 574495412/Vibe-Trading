"""Close failed hypotheses and inspect stable native benches/financial files."""
from contextlib import closing
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
import csv,json,math,os,sqlite3
from common import HERE,read,save,sha

def main():
 result=read(HERE/'results.json');assert result['actual_successful_native_accounts']==4 and not result['selected_new_candidate']
 batch=HERE/'runtime/accounts_v1';assert read(batch/'completion.json')['tool_success']==4
 assert read(HERE/'native_process_result.json')['returncode']==0
 def snapshot(target):
  assert not target.exists()
  with closing(sqlite3.connect((batch/'strategy_store.db').as_uri()+'?mode=ro',uri=True))as src:
   with closing(sqlite3.connect(target))as dest:src.backup(dest)
 snapshot(HERE/'strategy_store_before_rejection.sqlite')
 (HERE/'hypotheses_before_rejection.json').write_bytes((batch/'hypotheses.json').read_bytes())
 financial={}
 for a in result['accounts']:
  run=Path(a['run_dir'])
  for rel in ['artifacts/equity.csv','artifacts/positions.csv','artifacts/target_positions.csv',
   'artifacts/fills.jsonl','artifacts/metrics.csv','artifacts/corporate_action_journal.json',
   'artifacts/cash_account_journal.json','config.json','code/signal_engine.py','data_bridge.yaml','state.json']:
   financial[str(run/rel)]=sha(run/rel)
 os.environ.update(VIBE_TRADING_HOME=str(batch),VIBE_TRADING_HYPOTHESES_PATH=str(batch/'hypotheses.json'),
  VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch/'strategy_store.db'),
  VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(batch))
 from src.config.accessor import get_env_config,reset_env_config
 reset_env_config()
 assert Path(get_env_config().paths.vibe_trading_strategy_store_db_path).resolve()==batch/'strategy_store.db'
 from src.tools.hypothesis_tool import UpdateHypothesisTool
 from src.tools.sdm_status_tool import SdmStatusTool
 from src.strategy_store._shared import get_store
 assert get_store().db_path.resolve()==batch/'strategy_store.db'
 receipts=[]
 for a in result['accounts']:
  note=(f"Complete native fixed-window research; calendarCAGR={a['calendar_cagr']:.10f},maxDD={a['max_drawdown']:.10f};"
   "failed50percentCAGR/25percentDDtarget. "
   +('CFTCsigncandidateunderperformsoriginalandmatchedfullcontrol;no sign/lag/budgetretune.'if a['policy']=='cot_switch'
     else'Matchedavailabilityexposurecontrolonly,not a predictiveCFTCalpha;no strategy promotion.'))
  kwargs=dict(hypothesis_id=a['hypothesis_id'],status='rejected',invalidation_notes=note)
  value=json.loads(UpdateHypothesisTool().execute(**kwargs));assert value['status']=='ok'and value['hypothesis']['status']=='rejected'
  receipts.append(dict(tool='update_hypothesis',arguments=kwargs,result=value))
  kwargs=dict(action='disable',artifact_id=a['artifact_id'],reason=note)
  value=json.loads(SdmStatusTool().execute(**kwargs));assert value['status']=='ok'
  receipts.append(dict(tool='sdm_status',arguments=kwargs,result=value))
 save(HERE/'hypothesis_rejection_receipts.json',receipts)
 (HERE/'hypotheses_after_rejection.json').write_bytes((batch/'hypotheses.json').read_bytes())
 snapshot(HERE/'strategy_store_snapshot.sqlite')
 for path,digest in financial.items():assert sha(path)==digest,path
 checks=[]
 with closing(sqlite3.connect((HERE/'strategy_store_snapshot.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True))as db:
  db.row_factory=sqlite3.Row
  assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==4
  artifacts=[dict(r)for r in db.execute('SELECT id,type,status,disabled_at FROM artifacts')]
  assert len(artifacts)==4 and all(r['status']=='disabled'and r['disabled_at']for r in artifacts)
  for a in result['accounts']:
   run=Path(a['run_dir']);assert read(run/'state.json')['status']=='success'
   assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
   b=[dict(row)for row in db.execute('SELECT * FROM bench_history WHERE artifact_id=?',(a['artifact_id'],))]
   assert len(b)==1 and b[0]['bench_type']=='initial'and b[0]['run_dir']==str(run)
   assert abs(b[0]['annual_return']-a['native_annual_return'])<2e-6
   assert abs(b[0]['max_drawdown']-a['max_drawdown'])<2e-6
   with (run/'artifacts/equity.csv').open()as stream:nav=list(csv.DictReader(stream))
   assert len(nav)==877 and nav[0]['timestamp'].startswith('2023-04-03')and nav[-1]['timestamp'].startswith('2026-09-30')
   values=[Decimal(10000)]+[Decimal(row['equity'])for row in nav]
   peak=values[0];dd=Decimal(0)
   for v in values:peak=max(peak,v);dd=min(dd,v/peak-1)
   days=(datetime.fromisoformat(nav[-1]['timestamp'])-datetime.fromisoformat(nav[0]['timestamp'])).days
   cagr=math.expm1(math.log(float(values[-1]/values[0]))*365.25/days)
   assert abs(cagr-a['calendar_cagr'])<1e-12 and abs(float(dd)-a['max_drawdown'])<1e-12
   fees=sum((Decimal(str(json.loads(line)['fee']))for line in(run/'artifacts/fills.jsonl').read_text().splitlines()),Decimal(0))
   assert abs(float(fees)-a['fees'])<1e-8
   assert a['target_cells_checked']==441131 and a['max_target_error']<1e-12
   assert a['max_nav_error']<1e-5 and a['max_cash_error']<1e-5 and not a['meets_50_25']
   checks.append(dict(key=a['key'],calendar_cagr=cagr,max_drawdown=float(dd),summed_fill_fees=float(fees),
    nav_rows=len(nav),actual_initial_bench=b[0],target_cells_checked=a['target_cells_checked'],
    remaining_unknown_right_realization=a['remaining_unknown_right_realization']))
 original=read(HERE/'independent_input_verification.json')['original14financial_files_exact']
 for path,digest in original.items():assert sha(path)==digest,path
 save(HERE/'final_verification.json',dict(at=datetime.now(timezone.utc).isoformat(),
  native_attempts=4,complete_native_accounts=4,actual_initial_benches=4,unknown_accounts=0,
  hypotheses_rejected=4,isolated_artifacts_disabled=4,financial_files_unchanged_by_lifecycle_update=financial,
  independent_native_NAV_rows=3508,actual_fill_fee_rows=sum(a['fill_count']for a in result['accounts']),
  actual_native_target_cells_verified=sum(a['target_cells_checked']for a in result['accounts']),checks=checks,
  snapshot=str(HERE/'strategy_store_snapshot.sqlite'),snapshot_sha256=sha(HERE/'strategy_store_snapshot.sqlite'),
  original14financial_files_exact=original,calendar_annualization_distinct_from_native252bar_bench=True,
  new_accepted_alphas=0,goal_complete=False,independent_OOS=False,orders=0,services_changed=False))
 print('FINAL_NATIVE_VERIFIED',4,3508,sum(a['fill_count']for a in result['accounts']),sum(a['target_cells_checked']for a in result['accounts']),flush=True)

if __name__=='__main__':main()
