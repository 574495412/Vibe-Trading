"""Real isolated hypothesis/config/SignalEngine/backtest/SQLite chain."""
from pathlib import Path
from datetime import datetime,timezone
from dataclasses import asdict
import ast,json,os,re,shutil,sqlite3,time,traceback
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha

def main():
 assert not(HERE/'native_results.json').exists()
 p=read(HERE/'protocol.json');f=read(HERE/'implementation_freeze.json');prep=read(HERE/'prepared.json')
 for group in ['files','inputs']:
  for path,h in f[group].items():assert sha(path)==h,path
 for row in prep['checks']:assert sha(row['prepared'])==row['prepared_sha256']
 for path,h in p['original14financial_files_exact'].items():assert sha(path)==h,path
 out=HERE/'runtime/accounts';out.mkdir(exist_ok=False)
 os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),
   VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
   VIBE_TRADING_ALLOWED_FILE_ROOTS=str(ROOT),VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(out/'matplotlib'))
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.hypothesis_tool import CreateHypothesisTool
 from src.tools.autopilot_tool import GenerateBacktestConfigTool,ScaffoldSignalEngineTool,LinkAutopilotBacktestTool
 from src.tools.sdm_register_tool import SdmRegisterTool
 from src.tools.sdm_status_tool import SdmStatusTool
 from src.tools.backtest_tool import run_backtest
 from src.strategy_store._shared import get_store
 st=get_store();assert st.db_path.resolve()==(out/'strategy_store.db').resolve()
 owners={**f['files'],str(HERE/'run_native.py'):sha(HERE/'run_native.py'),str(HERE/'prepared.json'):sha(HERE/'prepared.json')}
 save(HERE/'execution_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_any_new_account=True,owners=owners,prepared_quote_files={r['prepared']:r['prepared_sha256'] for r in prep['checks']},economic_protocol_sha256=sha(HERE/'protocol.json')))
 template=(HERE/'signal_engine.py').read_text();results=[];receipts=[];links=[];immutable={}
 for parent in p['baseline_runs'].values():
  for file in(Path(parent)/'artifacts').glob('ohlcv_*.csv'):immutable[sha(file)]=file
 def call(tool,**kw):
  r=json.loads(tool.execute(**kw));receipts.append(dict(tool=tool.name,arguments=kw,result=r));save(out/'tool_receipts.json',receipts)
  assert r['status']=='ok',r
  return r
 for policy in p['policies']:
  for cost in p['costs']:
   assert shutil.disk_usage(HERE).free>p['resources']['minimum_free_bytes']
   key=policy+'_'+cost;parent=Path(p['baseline_runs'][cost]);base=read(parent/'config.json');row=dict(key=key,policy=policy,cost=cost,complete=False,actual_initial_benches=0);artifact=None;started=time.monotonic()
   print('START_NATIVE_IBS',key,flush=True)
   try:
    h=call(CreateHypothesisTool(),title=HERE.name+'_'+key,status='testing',universe='equity_us',
      thesis='Frozen published CutlerRSI3 and IBS paperA,US495/nextopen/baselinepriority cash adaptation;no parameter rescue',
      signal_definition=p['source_method']+';'+p['state_interpretation']+';'+policy,data_sources=['local'],skills=['strategy-dev-manager'],invalidation_notes=p['no_rescue'])
    hid=h['hypothesis']['hypothesis_id'];row['hypothesis_id']=hid
    generated=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date=base['start_date'],end_date=base['end_date'])
    run=Path(generated['run_dir']);row['run_dir']=str(run);call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run))
    code=(parent/'code/signal_engine.py').read_text() if policy=='baseline' else re.sub("(?m)^POLICY = .+$",f'POLICY = {policy!r}',template)
    ast.parse(code);signal=run/'code/signal_engine.py';signal.write_text(code)
    artifact=call(SdmRegisterTool(),artifact_type='strategy',name=HERE.name+'_'+key,hypothesis_id=hid,universe='equity_us',
      source_url=p['source_paper'],signal_engine_path=str(signal),signal_definition=p['source_method']+';policy='+policy,
      entry_rules=p['basket_adaptation'],exit_rules='RSIlatch0;filteredalsoIBS>.5;nextopen;actualfundedcampaigns',
      position_sizing=p['entry_size'],intended_use='Frozen historical native research only',limitations=';'.join(p['limits']))['artifact'];row['artifact_id']=artifact['id']
    cfg=dict(base,artifact_id=artifact['id'],bench_type='initial')
    if policy=='baseline':bridge=parent/'data_bridge.yaml'
    else:
     cfg.pop('rebalance_mask',None)
     cfg.update(position_adjustment='hold',us_cash_day_orders=True,us_cash_day_split_rebase=True,us_cash_day_successor_retirement=True)
     bridge=Path(prep['source_bridge'])
    save(run/'config.json',cfg);shutil.copyfile(bridge,run/'data_bridge.yaml');os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
    result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result)
    benches=[asdict(b) for b in st.get_bench_history(artifact['id'])];save(run/'bench_readback.json',benches)
    row.update(native_status=result.get('status'),native_error=result.get('error'),actual_initial_benches=len(benches))
    if result.get('status')=='ok':
     assert result['bench_record']['status']=='recorded' and len(benches)==1
     call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes='Actual sourcepaperA/cash/nextopen strategy;ETF andportfolio differences retained')
     eq=pd.read_csv(run/'artifacts/equity.csv',index_col=0,parse_dates=True,float_precision='round_trip')
     assert len(eq)==877 and str(eq.index[0].date())=='2023-04-03' and str(eq.index[-1].date())=='2026-09-30'
     nav=np.r_[10000.,eq.equity.to_numpy()];span=(eq.index[-1]-eq.index[0]).days
     cagr=float((nav[-1]/10000.)**(365.25/span)-1);dd=float((nav/np.maximum.accumulate(nav)-1).min())
     row.update(complete=True,calendar_cagr=cagr,max_drawdown=dd,meets_50_25=bool(cagr>=.5 and dd>=-.25))
    else:
     assert not benches;row.update(calendar_cagr=None,max_drawdown=None,full_window_result='UNKNOWN')
    # Never link a writer. Tool has returned after its subprocess closes.
    for file in(run/'artifacts').glob('ohlcv_*.csv'):
     digest=sha(file);prior=immutable.get(digest)
     if prior is not None:
      assert file.read_bytes()==prior.read_bytes();temp=file.with_suffix('.dedup');os.link(prior,temp);os.replace(temp,file)
      links.append(dict(path=str(file),source=str(prior),sha256=digest))
     else:immutable[digest]=file
   except Exception as error:
    row.update(error=repr(error),traceback=traceback.format_exc(),full_window_result='UNKNOWN_native_or_validation_failure')
   finally:
    if artifact is not None:call(SdmStatusTool(),action='disable',artifact_id=artifact['id'],reason='Frozen research only;retain all source failures/UNKNOWN,not deployment')
    row['elapsed_seconds']=time.monotonic()-started;results.append(row);save(HERE/'native_progress.json',results);save(HERE/'storage_links.json',links)
    print('DONE_NATIVE_IBS',key,row.get('native_status'),row.get('calendar_cagr'),row.get('max_drawdown'),flush=True)
   if policy=='baseline':
    assert row['complete'],'Unchanged baseline must complete before source strategies'
    original=read(HERE.parent/'pairwise_rank_strategy_native_20261115_v1/protocol.json')['original_financial_hashes'][cost]
    for name,h in original.items():assert sha(Path(row['run_dir'])/name)==h,(key,name,'baselinechanged')
 for path,h in owners.items():assert sha(path)==h,path
 for path,h in p['original14financial_files_exact'].items():assert sha(path)==h,path
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
  counts=dict(artifacts=db.execute('SELECT count(*) FROM artifacts').fetchone()[0],disabled=db.execute("SELECT count(*) FROM artifacts WHERE status='disabled'").fetchone()[0],benches=db.execute('SELECT count(*) FROM bench_history').fetchone()[0])
 assert len(results)==6 and counts['artifacts']==counts['disabled']==6 and counts['benches']==sum(r['actual_initial_benches'] for r in results)
 save(HERE/'native_results.json',dict(status='six_attempts_terminal',accounts=results,attempts=6,completed_accounts=sum(r['complete'] for r in results),actual_initial_benches=counts['benches'],counts=counts,new_Registry=0,new_FA=0,goal_complete=False,independent_OOS=False))
 print('NATIVE_IBS_COHORT_TERMINAL',counts,flush=True)
if __name__=='__main__':main()
