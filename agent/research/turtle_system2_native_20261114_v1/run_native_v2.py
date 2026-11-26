"""Actual native full-window controls and frozen source strategy attempts."""
from pathlib import Path
from dataclasses import asdict
import hashlib,json,os,shutil,sqlite3
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')

def main():
    out=HERE/'runtime';assert not(out/'accounts.json').exists()
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(out/'matplotlib'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool,ScaffoldSignalEngineTool,LinkAutopilotBacktestTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
    freeze=read(HERE/'execution_freeze_v2.json');hashes={**freeze['owner_hashes'],**freeze['input_hashes']}
    for p,h in hashes.items():assert sha(p)==h,p
    prepared=read(out/'inputs/prepared.json')
    refs=read(HERE.parent/'cash_unit_ladder_native_20261114_v1/native_results.json')['cases'][2:]
    receipts=[];results=[]
    def call(tool,**kw):
        value=json.loads(tool.execute(**kw));receipts.append(dict(tool=tool.name,arguments=kw,result=value));save(out/'tool_receipts.json',receipts)
        assert value['status']=='ok',value;return value
    for key in read(HERE/'protocol.json')['predeclared_runs']:
        assert shutil.disk_usage(HERE).free>1024**3
        source=key.startswith('source_');cost=key.rsplit('_',1)[1];scale=1 if cost=='standard' else 2
        item=prepared['source'if source else'baseline'];print('START',key,flush=True)
        for p,h in item['input_hashes'].items():assert sha(p)==h,p
        h=call(CreateHypothesisTool(),title=key+'_'+HERE.name,universe='equity_us',status='testing',thesis='Frozen source System2 cash-equity adaptation under original account contract'if source else'Unchanged baseline parity control',signal_definition='55daybreakout,20dayexit,weeklyN,actualfillhalfNadds,nativefunded4/6/10/12unitlimits'if source else'Unchanged original',data_sources=['local'],skills=['strategy-dev-manager'],invalidation_notes='Retain UNKNOWN and failed outcomes;no source/window/cost rescue;not futures return replication')
        hid=h['hypothesis']['hypothesis_id'];g=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date='2023-03-31',end_date='2026-09-30');run=Path(g['run_dir'])
        call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run));signal=run/'code/signal_engine.py'
        ref=next(r for r in refs if r['key']=='baseline_'+cost)
        shutil.copyfile(HERE/'signal_engine.py'if source else Path(ref['run_dir'])/'code/signal_engine.py',signal)
        config=read(item['base_config'])if source else read(Path(ref['run_dir'])/'config.json')
        if source:
            config.update(us_cash_day_orders=True,us_cash_day_units=True,us_cash_unit_split_rebase=True,us_cash_unit_limits=read(out/'inputs/unit_limits.json'),us_cash_unit_compact_journal=True,us_cash_unit_journal_gzip=True,position_adjustment='hold',us_commission=.003*scale,us_minimum_fee=1.*scale,slippage_us=.001*scale)
            config.pop('rebalance_mask',None);config.pop('research_selector_state_trace',None)
        artifact=call(SdmRegisterTool(),artifact_type='strategy',name=key+'_'+HERE.name,universe='equity_us',hypothesis_id=hid,signal_engine_path=str(signal),signal_definition='Frozen original-source System2 long-only adaptation'if source else'Exact original baseline control',entry_rules='55sessionhigh+.01,nextintradaystop,halfNactualfilladds'if source else'Original unchanged',exit_rules='20sessionlow-.01 or eachunit2Nstop;native terminalclose'if source else'Original unchanged',position_sizing='1percentnotional/N,weeklysheet,original-lossstepadaptation,nativecashandunitcaps'if source else'Original unchanged',intended_use='Historical research only',limitations='Source futures/shorts,weekly sheets,subjective annual account and tick path not replicated;unsupported held actions UNKNOWN')['artifact']
        config.update(artifact_id=artifact['id'],bench_type='initial');save(run/'config.json',config);shutil.copyfile(item['bridge'],run/'data_bridge.yaml');os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
        result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result)
        row=dict(key=key,source_strategy=source,run_dir=str(run),artifact_id=artifact['id'],hypothesis_id=hid,status=result.get('status'),error=result.get('error'),bench=result.get('bench_record'))
        if result.get('status')=='ok':call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes='Frozen source cash adaptation;original fullwindow and fees;no deployment')
        benches=[asdict(b)for b in get_store().get_bench_history(artifact['id'])];save(run/'bench_readback.json',benches);row['actual_bench_rows']=len(benches)
        call(SdmStatusTool(),action='detail',artifact_id=artifact['id']);call(SdmStatusTool(),action='disable',artifact_id=artifact['id'],reason='Frozen historical research;retain rejected/UNKNOWN;no promotion')
        if result.get('status')=='ok':
            assert result['bench_record']['status']=='recorded'and len(benches)==1
            art=run/'artifacts';equity=pd.read_csv(art/'equity.csv',float_precision='round_trip');values=equity.equity.to_numpy()
            row.update(calendar_cagr=float((values[-1]/config['initial_cash'])**(365.25/(pd.Timestamp(config['end_date'])-pd.Timestamp(config.get('evaluation_start_date',config['start_date']))).days)-1),max_drawdown=float((values/np.maximum.accumulate(np.r_[config['initial_cash'],values])[1:]-1).min()))
            if not source:
                files=['equity.csv','positions.csv','target_positions.csv','fills.jsonl','trades.csv','cash_account_journal.json','corporate_action_journal.json'];assert all(sha(art/f)==sha(Path(ref['run_dir'])/'artifacts'/f)for f in files)
                row.update(exact_baseline_financial_files=files,prior_run=ref['run_dir'])
        else:
            assert source and len(benches)==0;row.update(financial_result='UNKNOWN',calendar_cagr=None,max_drawdown=None)
        results.append(row);save(out/'accounts.json',results);print('DONE',key,row['status'],row.get('calendar_cagr'),row.get('error'),flush=True)
    for p,h in hashes.items():assert sha(p)==h,p
    with sqlite3.connect(out/'strategy_store.db')as db:assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0]==4
    save(out/'completion.json',dict(actual_attempts=4,native_successes=sum(r['status']=='ok'for r in results),actual_bench_rows=sum(r['actual_bench_rows']for r in results),goal_complete=False,new_factor_analysis_calls=0,orders=0,services_changed=False))
    print('NATIVE_SYSTEM2_ATTEMPTS_COMPLETE',flush=True)

if __name__=='__main__':main()
