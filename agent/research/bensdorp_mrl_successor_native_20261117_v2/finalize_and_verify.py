"""Close failed hypotheses after independent native path and SQLite readback."""
from contextlib import closing
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
import csv,json,math,os,sqlite3
from common import HERE,read,save,sha

def main():
 r=read(HERE/'results.json');batch=HERE/'runtime/accounts_v1'
 assert r['actual_successful_native_accounts']==6 and not r['unknown_accounts']and not r['selected_new_candidate']
 assert read(batch/'completion.json')['tool_success']==6
 assert all(not a['meets_50_25']for a in r['accounts'])
 def snapshot(target):
  assert not target.exists()
  with closing(sqlite3.connect((batch/'strategy_store.db').as_uri()+'?mode=ro',uri=True))as src:
   with closing(sqlite3.connect(target))as dst:src.backup(dst)
 snapshot(HERE/'strategy_store_before_rejection.sqlite')
 (HERE/'hypotheses_before_rejection.json').write_bytes((batch/'hypotheses.json').read_bytes())
 financial={}
 for a in r['accounts']:
  run=Path(a['run_dir'])
  for rel in ['artifacts/equity.csv','artifacts/positions.csv','artifacts/target_positions.csv','artifacts/fills.jsonl','artifacts/metrics.csv','artifacts/trades.csv','artifacts/corporate_action_journal.json','artifacts/cash_account_journal.json','config.json','code/signal_engine.py','data_bridge.yaml','state.json']:
   financial[str(run/rel)]=sha(run/rel)
 os.environ.update(VIBE_TRADING_HOME=str(batch),VIBE_TRADING_HYPOTHESES_PATH=str(batch/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(batch))
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.hypothesis_tool import UpdateHypothesisTool
 from src.tools.sdm_status_tool import SdmStatusTool
 from src.strategy_store._shared import get_store
 assert get_store().db_path.resolve()==batch/'strategy_store.db'
 receipts=[]
 for a in r['accounts']:
  note=f"Complete unchanged-window native research;calendarCAGR={a['calendar_cagr']:.10f},DD={a['max_drawdown']:.10f};fails50/25. "+('Exact old MRL signal now complete;no retuning.'if a['policy']=='mrl_source'else'Execution regression control,notnewalpha.')
  for tool,kwargs in [(UpdateHypothesisTool(),dict(hypothesis_id=a['hypothesis_id'],status='rejected',invalidation_notes=note)),(SdmStatusTool(),dict(action='disable',artifact_id=a['artifact_id'],reason=note))]:
   value=json.loads(tool.execute(**kwargs));assert value['status']=='ok'
   receipts.append(dict(tool=tool.name,arguments=kwargs,result=value))
 save(HERE/'hypothesis_rejection_receipts.json',receipts)
 (HERE/'hypotheses_after_rejection.json').write_bytes((batch/'hypotheses.json').read_bytes())
 snapshot(HERE/'strategy_store_snapshot.sqlite')
 for path,digest in financial.items():assert sha(path)==digest,path
 checks=[]
 with closing(sqlite3.connect((HERE/'strategy_store_snapshot.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True))as db:
  db.row_factory=sqlite3.Row
  assert db.execute('select count(*)from bench_history').fetchone()[0]==6
  assert db.execute("select count(*)from artifacts where status='disabled'").fetchone()[0]==6
  for a in r['accounts']:
   run=Path(a['run_dir']);assert read(run/'state.json')['status']=='success'
   benches=[dict(x)for x in db.execute('select *from bench_history where artifact_id=?',(a['artifact_id'],))]
   assert len(benches)==1 and benches[0]['bench_type']=='initial'and benches[0]['run_dir']==str(run)
   assert abs(benches[0]['annual_return']-a['native_annual_return'])<2e-6 and abs(benches[0]['max_drawdown']-a['max_drawdown'])<2e-6
   with (run/'artifacts/equity.csv').open()as f:nav=list(csv.DictReader(f))
   assert len(nav)==877 and nav[0]['timestamp'].startswith('2023-04-03')and nav[-1]['timestamp'].startswith('2026-09-30')
   values=[Decimal(10000)]+[Decimal(x['equity'])for x in nav];peak=values[0];dd=Decimal(0)
   for v in values:peak=max(peak,v);dd=min(dd,v/peak-1)
   days=(datetime.fromisoformat(nav[-1]['timestamp'])-datetime.fromisoformat(nav[0]['timestamp'])).days
   cagr=math.expm1(math.log(float(values[-1]/values[0]))*365.25/days)
   fees=sum((Decimal(str(json.loads(line)['fee']))for line in(run/'artifacts/fills.jsonl').read_text().splitlines()),Decimal(0))
   assert abs(cagr-a['calendar_cagr'])<1e-12 and abs(float(dd)-a['max_drawdown'])<1e-12 and abs(float(fees)-a['fees'])<1e-8
   conversion=[]
   if a['policy']=='mrl_source':
    assert sha(run/'code/signal_engine.py')==read(HERE/'execution_prestate.json')['unchanged_strategy_sha256']
    action=[x for x in read(run/'artifacts/corporate_action_journal.json')if x['symbol']=='PARA.US']
    assert len(action)==1 and action[0]['held_size']>0
    x=action[0];q=x['held_size'];assert x['date']=='2025-08-07'and x['successor_processing_phase']=='close'
    assert x['stock_successor_entitlement']['whole_child_quantity']==q and x['stock_successor_entitlement']['cash_created']==0
    fills=[json.loads(line)for line in(run/'artifacts/fills.jsonl').read_text().splitlines()]
    sale=[f for f in fills if f['symbol']=='PSKY.US'];assert len(sale)==1 and sale[0]['signed_quantity']==-q and sale[0]['timestamp'].startswith('2025-08-08')and sale[0]['reason']=='modeled_delivered_share_sale'
    assert not any(f['symbol']in {'PARA.US','PSKY.US'}and f['timestamp'].startswith('2025-08-07')for f in fills)
    conversion=[dict(date=x['date'],parent='PARA.US',child='PSKY.US',quantity=q,next_open_sale=sale[0])]
   checks.append(dict(key=a['key'],calendar_cagr=cagr,max_drawdown=float(dd),fees=float(fees),actual_initial_bench=benches[0],conversion=conversion))
 with closing(sqlite3.connect((HERE/'strategy_store_before_rejection.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True))as old:
  with closing(sqlite3.connect((HERE/'strategy_store_snapshot.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True))as now:
   assert old.execute('select *from bench_history order by id').fetchall()==now.execute('select *from bench_history order by id').fetchall()
 frozen=read(HERE/'implementation_freeze.json')
 for group in ['owner_hashes','input_hashes']:
  for p,digest in frozen[group].items():assert sha(p)==digest,p
 for p,digest in read(HERE/'protocol.json')['original14financial_files_exact'].items():assert sha(p)==digest,p
 save(HERE/'final_verification.json',dict(at=datetime.now(timezone.utc).isoformat(),native_attempts=6,complete_native_accounts=6,actual_initial_benches=6,unknown_accounts=0,hypotheses_rejected=6,isolated_artifacts_disabled=6,financial_files_unchanged_by_lifecycle_update=financial,independent_native_NAV_rows=sum(a['equity_rows']for a in r['accounts']),actual_fill_rows=sum(a['fill_count']for a in r['accounts']),native_target_cells_checked=sum(a['target_cells_checked']for a in r['accounts']),checks=checks,original14financial_files_exact=True,unchanged_source_strategy=True,prior_two_UNKNOWN_preserved=True,new_network_requests=0,orders=0,services_changed=False,goal_complete=False))
 print('FINAL_NATIVE_VERIFIED',6,6,flush=True)

if __name__=='__main__':main()
