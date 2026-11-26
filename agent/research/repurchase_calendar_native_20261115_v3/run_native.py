"""Native hypothesis/config/scaffold/backtest/link/SQLite lifecycle;no simulator."""
from pathlib import Path
from datetime import datetime,timezone
from dataclasses import asdict
import ast,json,hashlib,os,shutil,sqlite3
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert read(HERE/'prepare_v2_process_receipt.json')['actual_exit_code']==0
 out=HERE/'runtime';out.mkdir(exist_ok=False)
 frozen=read(HERE/'implementation_freeze_v2.json');deps={**frozen['owner_hashes'],**frozen['input_hashes'],str(HERE/'context.json'):sha(HERE/'context.json'),str(HERE/'prepared.json'):sha(HERE/'prepared.json'),str(HERE/'run_native.py'):sha(HERE/'run_native.py')}
 for p,h in deps.items():assert sha(p)==h,p
 save(HERE/'account_implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_actual_native_accounts=True,files=deps))
 os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE.parent),VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(out/'matplotlib'))
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.hypothesis_tool import CreateHypothesisTool
 from src.tools.autopilot_tool import GenerateBacktestConfigTool,ScaffoldSignalEngineTool,LinkAutopilotBacktestTool
 from src.tools.sdm_register_tool import SdmRegisterTool
 from src.tools.sdm_status_tool import SdmStatusTool
 from src.tools.backtest_tool import run_backtest
 from src.strategy_store._shared import get_store
 assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
 protocol=read(HERE/'protocol.json');bases=read(HERE/'baseline_runs.json');receipts=[];accounts=[]
 def call(tool,**kw):
  result=json.loads(tool.execute(**kw));receipts.append(dict(tool=tool.name,arguments=kw,result=result));save(out/'tool_receipts.json',receipts);assert result['status']=='ok',result;return result
 signal_code='''import json
from pathlib import Path
import pandas as pd
from src.quantlib.repurchase_calendar import RepurchaseCalendarPolicy
class SignalEngine:
    def __init__(self):
        self.policy=RepurchaseCalendarPolicy(json.loads(Path(CONTEXT).read_text()))
    def generate(self,data_map):
        return {s:pd.Series(0.,index=f.index)for s,f in data_map.items()}
    def plan_cash_day_orders(self,bars,state,timestamp):
        return self.policy.plan(bars,state,timestamp)
'''.replace('CONTEXT',repr(str(HERE/'context.json')))
 ast.parse(signal_code)
 for key in protocol['cases']:
  assert shutil.disk_usage(HERE).free>1024**3
  cost=key.rsplit('_',1)[1];source=key.startswith('source_');prior=Path(bases[cost]['run_dir']);title=HERE.name+'_'+key;print('START',key,flush=True)
  hypothesis=call(CreateHypothesisTool(),title=title,universe='equity_us',status='testing',thesis='Source-inspired daily SECintentions-only3localcalendar-dayeventstrategy with explicit unknown-stop'if source else'Exactoriginaladaptivebudgetmonthlybaselinecontrol',signal_definition=protocol['notification']+';'+protocol['clocks']if source else'ByteexactoriginalSignalEngine/quotes/configfinancialcontract',data_sources=['local'],skills=['strategy-dev-manager'],invalidation_notes=protocol['no_rescue'])['hypothesis'];hid=hypothesis['hypothesis_id']
  generated=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date='2023-03-31',end_date='2026-09-30');run=Path(generated['run_dir']);call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run));signal=run/'code/signal_engine.py';cfg=read(prior/'config.json');shutil.copyfile(prior/'data_bridge.yaml',run/'data_bridge.yaml')
  if source:
   signal.write_text(signal_code);cfg.pop('rebalance_mask',None);cfg.update(position_adjustment='hold',us_cash_day_orders=True)
  else:shutil.copyfile(prior/'code/signal_engine.py',signal)
  artifact=call(SdmRegisterTool(),artifact_type='strategy',name=title,universe='equity_us',hypothesis_id=hid,source_url='https://github.com/QuantConnect/Documentation/tree/22c9609c95843e716471c5bd5c129c69a483e281',signal_engine_path=str(signal),signal_definition=protocol['notification']if source else'Originalmonthlybaseline',entry_rules=protocol['execution']if source else'OriginalmonthlyTop10drop1',exit_rules=protocol['clocks']if source else'Originalmonthlydropout',position_sizing=protocol['sizing']if source else'Originaladaptivebudget',intended_use='Historicalconditionalresearchonly',limitations=protocol['promotion'])['artifact']
  cfg.update(artifact_id=artifact['id'],bench_type='initial');save(run/'config.json',cfg);os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
  result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result)
  record=dict(key=key,run_dir=str(run),artifact_id=artifact['id'],hypothesis_id=hid,status=result.get('status'),bench_record=result.get('bench_record'),source_replication=False,target_eligible=False,calendar_cagr=None,max_drawdown=None)
  if result.get('status')=='ok':call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes='Actualnativecashresearch;conditionalcapturedsources;noOOS/paper/liveclaim')
  benches=[asdict(b)for b in get_store().get_bench_history(artifact['id'])];save(run/'bench_readback.json',benches);record['actual_bench_rows']=len(benches);call(SdmStatusTool(),action='detail',artifact_id=artifact['id']);call(SdmStatusTool(),action='disable',artifact_id=artifact['id'],reason='Researchonly;retainfrozenfailure/UNKNOWNandcoveragegaps;noactivation')
  if result.get('status')=='ok':
   assert result['bench_record']['status']=='recorded'and len(benches)==1
   art=run/'artifacts';nav=pd.read_csv(art/'equity.csv',float_precision='round_trip').equity.to_numpy();begin=pd.Timestamp(cfg['evaluation_start_date']);end=pd.Timestamp(cfg['end_date']);record.update(calendar_cagr=float((nav[-1]/10000)**(365.25/(end-begin).days)-1),max_drawdown=float((nav/np.maximum.accumulate(np.r_[10000,nav])[1:]-1).min()))
   if not source:
    files=['equity.csv','positions.csv','target_positions.csv','fills.jsonl','trades.csv','cash_account_journal.json','corporate_action_journal.json'];assert all(sha(art/f)==sha(prior/'artifacts'/f)for f in files);record['original_financial_files_exact']=files
   else:record['frozen_target_met_conditionally']=record['calendar_cagr']>=.5 and record['max_drawdown']>=-.25
  else:
   assert source and not benches;record['full_window_result']='UNKNOWN';record['error']=result
  accounts.append(record);save(out/'accounts.json',accounts);print('DONE',key,record['status'],record['calendar_cagr'],flush=True)
 for p,h in deps.items():assert sha(p)==h,p
 with sqlite3.connect(out/'strategy_store.db')as db:assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0]==2
 save(HERE/'accounts_complete.json',dict(status='native2source_attempts_terminal',native_attempts=2,native_successes=sum(r['status']=='ok'for r in accounts),actual_benches=sum(r['actual_bench_rows']for r in accounts),new_factor_analysis_calls=0,new_Registry_definitions=0,all2clones_disabled=True,baseline_accounts_reused_not_new=2,goal_complete=False))
 print('NATIVE_EVENT_STRATEGY_COMPLETE',flush=True)
if __name__=='__main__':main()
