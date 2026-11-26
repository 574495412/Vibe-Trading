"""Run the bounded minute adaptation through the owning native lifecycle."""
import os,sys,ast,json
from pathlib import Path
from dataclasses import asdict
from common import HERE,ROOT,read,save,sha

def main():
 out=HERE/'runtime/orb_accounts_v1';out.mkdir(parents=True,exist_ok=False)
 os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(out/'matplotlib'))
 sys.path.insert(0,str(ROOT/'agent'))
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.hypothesis_tool import CreateHypothesisTool
 from src.tools.sdm_register_tool import SdmRegisterTool
 from src.tools.sdm_status_tool import SdmStatusTool
 from src.tools.autopilot_tool import GenerateBacktestConfigTool,ScaffoldSignalEngineTool,LinkAutopilotBacktestTool
 from src.tools.backtest_tool import run_backtest
 from src.strategy_store._shared import get_store
 import yaml,pandas as pd,exchange_calendars as xcals
 assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
 acquired=read(HERE/'minute_acquisition.json');plan=read(acquired['protocol']);symbols=[r['symbol'] for r in acquired['receipts'] if r['status']=='grid_complete']
 # Excluding a failed minute grid is an explicit conditional pilot scope, not
 # an assertion that the original universe or full strategy was reproduced.
 frozen={'kind':'conditional minute adaptation; not seconds/limit-order reproduction','period':['2026-09-01','2026-09-30'],'symbols':symbols,'nonadmitted':[r['symbol'] for r in acquired['receipts'] if r['status']!='grid_complete'],'costs':['standard','stress'],'entry_risk':.001,'gate':'Research engineering only: one month is insufficient for strategy qualification irrespective of result','source_sha256':sha(HERE/'orb_signal.py'),'original_source':str(HERE.parent/'github_candidates_20261110_v1/source_manifest.json')}
 save(out/'protocol.json',frozen)
 raw={r['symbol']:r for r in acquired['receipts'] if r['status']=='grid_complete'}
 for r in raw.values():assert sha(r['path'])==r['sha256']
 bridge={'sources':[{'symbol':s,'type':'csv','path':r['path']} for s,r in raw.items()]}
 cal=xcals.get_calendar('XNYS',start='2026-08-01',end='2026-11-01');settle=[str(d.date()) for d in cal.sessions]
 receipts=[];accounts=[]
 def call(tool,**kw):
  result=json.loads(tool.execute(**kw));receipts.append({'tool':tool.name,'arguments':kw,'result':result});save(out/'tool_receipts.json',receipts);assert result.get('status')=='ok',result;return result
 for cost,scale in [('standard',1),('stress',2)]:
  key='US_ORB_MINUTE_'+cost
  h=call(CreateHypothesisTool(),title=key,status='testing',universe='equity_us',thesis='Pinned Alpaca rule family in a disclosed minute-close next-open adaptation; no premarket snapshot or seconds/queue reconstruction.',signal_definition='Opening fifteen minute high, >4% day gain, volume, dual MACD, actual filled state, source stops/3R/15:45 flatten',data_sources=['local'],skills=['minute-analysis','strategy-dev-manager'],invalidation_notes='Limited nine-stock, one-month conditional pilot and adjusted timing; cannot qualify profitability')['hypothesis'];hid=h['hypothesis_id']
  g=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date='2026-08-25',end_date='2026-09-30');run=Path(g['run_dir']);call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run))
  text=(HERE/'orb_signal.py').read_text();ast.parse(text);signal=run/'code/signal_engine.py';signal.write_text(text)
  a=call(SdmRegisterTool(),artifact_type='strategy',name=key,hypothesis_id=hid,universe='equity_us',source_url='https://github.com/alpacahq/Momentum-Trading-Example',signal_definition='Disclosed minute-close adaptation',entry_rules='Next observed minute open after completed bar rules',exit_rules='Source stop/MACD/3R and scheduled intraday liquidation',position_sizing='Initial cash 0.1% stop-distance risk, native whole shares and funded state',signal_engine_path=str(signal),developer='Local research',model_version=HERE.name,artifact_version=sha(signal),intended_use='Conditional research engineering only',limitations='One month, nine complete-grid source candidates; no premarket/seconds/limit-queue proof; not source reproduction')['artifact']
  cfg={'codes':symbols,'source':'local','interval':'1m','start_date':'2026-08-25','evaluation_start_date':'2026-09-01','end_date':'2026-09-30','initial_cash':10000,'position_adjustment':'rebalance','leverage':1,'us_cash_account':True,'us_whole_shares':True,'us_settlement_dates':settle,'us_unknown_cash_claim_value':'zero','us_corporate_actions':[],'us_commission':.003*scale,'us_minimum_fee':1.*scale,'slippage_us':.001*scale,'artifact_id':a['id'],'bench_type':'initial'}
  save(run/'config.json',cfg);(run/'data_bridge.yaml').write_text(yaml.safe_dump(bridge));os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
  result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result)
  if result.get('status')=='ok':call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes='Conditional minute pilot, not complete source replication')
  call(SdmStatusTool(),action='disable',artifact_id=a['id'],reason='One-month conditional minute adaptation cannot qualify source profitability')
  benches=[asdict(b) for b in get_store().get_bench_history(a['id'])];save(run/'bench_readback.json',benches)
  accounts.append({'key':key,'cost':cost,'run_dir':str(run),'status':result.get('status'),'bench':result.get('bench_record'),'artifact_id':a['id'],'bench_rows':len(benches)})
  save(out/'accounts.json',accounts);print('ORB',key,result.get('status'),result.get('bench_record'),flush=True)
 save(HERE/'orb_results.json',{'protocol':str(out/'protocol.json'),'accounts':accounts,'source_hashes':{str(ROOT/p):sha(ROOT/p) for p in ['agent/backtest/engines/base.py','agent/backtest/engines/us_cash_account.py']},'independent_oos':False,'production_eligible':False})
if __name__=='__main__':main()
