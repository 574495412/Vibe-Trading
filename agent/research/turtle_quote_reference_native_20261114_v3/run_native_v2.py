"""Actual native technical/control/source lifecycle;no external return engine."""
from pathlib import Path
from datetime import datetime,timezone
from dataclasses import asdict
import ast,hashlib,json,os,shutil,sqlite3
import numpy as np
import pandas as pd
import yaml
import exchange_calendars as xcals

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')

SIGNAL='''import pandas as pd
from backtest.loaders.us_quote_reference import USQuoteReference
class SignalEngine:
    def generate(self,data_map):return {s:pd.Series(0.,index=f.index)for s,f in data_map.items()}
    def plan_cash_day_orders(self,bars,state,timestamp):
        grid=USQuoteReference(timestamp.date());day=str(timestamp.date())
        if state['bootstrap']:
            return [dict(id='P-entry',kind='unit_ladder',symbol='P.US',quantity=1000,price=grid.boundary(.1,'above'),step_distance=.01,protective_distance=.04,stop_raise_distance=.01,max_units=1,metadata={}),dict(id='U-entry',kind='unit_ladder',symbol='U.US',quantity=100,price=grid.boundary(.9999,'above'),step_distance=.1,protective_distance=.4,stop_raise_distance=.1,max_units=1,metadata={})]
        if day=='2024-01-09':
            return [dict(id='P-exit',kind='unit_exit',symbol='P.US',campaign_id=state['positions']['P.US']['campaign']['id'],mode='stop',price=grid.boundary(.095,'below')),dict(id='U-exit',kind='unit_exit',symbol='U.US',campaign_id=state['positions']['U.US']['campaign']['id'],mode='stop',price=grid.boundary(1.,'below'))]
        return []
'''

def main():
    out=HERE/'runtime';out.mkdir(exist_ok=True);assert not(out/'accounts.json').exists()
    gate=read(HERE/'preflight_receipt.json');assert gate['status']=='passed'and gate['actual_exit_code']==0
    for path,h in gate['source_hashes'].items():assert sha(path)==h,path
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
    protocol=read(HERE/'protocol.json');prior_study=Path(protocol['source_study']);prior=read(prior_study/'runtime/accounts.json')
    assert sha(prior_study/'evidence_manifest.json')==protocol['source_study_manifest_sha256']
    frozen=read(HERE/'execution_freeze_v2.json');hashes=frozen['owner_hashes'];dependencies=frozen['input_hashes']
    prepared=read(out/'inputs/prepared.json');dependencies={**dependencies,**prepared['source_input_hashes'],prepared['source_bridge']:prepared['source_bridge_sha256']}
    for path,h in {**hashes,**dependencies}.items():assert sha(path)==h,path
    save(out/'execution_input_hashes.json',dependencies)
    calendar=xcals.get_calendar('XNYS');dates=calendar.sessions_in_range('2024-01-08','2024-01-18');sources=[]
    for symbol in ['P.US','U.US']:
        frame=pd.DataFrame(dict(open=.1,high=.12,low=.095,close=.11,volume=1000000.),index=dates)
        if symbol=='P.US':frame.loc['2024-01-10',['open','high','low','close']]=[.1,.11,.09,.1]
        else:
            frame[['open','high','low','close']]=[.9999,1.05,.99,1.01]
            frame.loc['2024-01-10',['open','high','low','close']]=[1.,1.05,.9998,1.01]
        frame.index.name='date';path=out/(symbol+'.csv');frame.to_csv(path);sources.append(dict(symbol=symbol,path=str(path),format='csv'))
    bridge=out/'technical_bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=sources)))
    receipts=[];results=[]
    def call(tool,**kw):
        value=json.loads(tool.execute(**kw));receipts.append(dict(tool=tool.name,arguments=kw,result=value));save(out/'tool_receipts.json',receipts);assert value['status']=='ok',value;return value
    for key in protocol['predeclared_account_cases']:
        assert shutil.disk_usage(HERE).free>1024**3
        technical=key.startswith('technical_');cost=key.rsplit('_',1)[1];scale=1 if cost=='standard' else 2
        print('START',key,flush=True)
        title=('ENGINEERING_ONLY_'if technical else'')+key+'_'+HERE.name
        h=call(CreateHypothesisTool(),title=title,universe='equity_us',status='testing',thesis='Native reference quote-grid fixture'if technical else'Unchanged source strategy or original baseline after custody integration',signal_definition='Exact prior source rules,inputs,fees and window;explicit native quote-reference profile;other source/account rules unchanged'if not technical else'Predeclared synthetic units and native grid inputs',data_sources=['local'],skills=['strategy-dev-manager'],invalidation_notes='Retain all failures and UNKNOWN;no production,rule/window/pool/cost rescue')
        hid=h['hypothesis']['hypothesis_id'];g=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date='2024-01-08'if technical else'2023-03-31',end_date='2024-01-18'if technical else'2026-09-30');run=Path(g['run_dir']);call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run));signal=run/'code/signal_engine.py'
        if technical:
            signal.write_text(SIGNAL);cfg=dict(codes=['P.US','U.US'],start_date='2024-01-08',evaluation_start_date='2024-01-09',end_date='2024-01-18',source='local',interval='1D',initial_cash=1000.,leverage=1,position_adjustment='hold',us_cash_account=True,us_whole_shares=True,us_complete_buy_allocation=True,us_cash_day_orders=True,us_cash_day_units=True,us_cash_unit_split_rebase=True,us_cash_unit_known_cash_merger_retirement=True,us_commission=.003*scale,us_minimum_fee=scale,slippage_us=.001*scale,us_corporate_actions=[],us_settlement_dates=list(calendar.sessions_in_range('2024-01-02','2024-02-29').strftime('%Y-%m-%d')),research_fixture_only=True)
            shutil.copyfile(bridge,run/'data_bridge.yaml')
        else:
            old=next(r for r in prior if r['key']==key);origin=Path(old['run_dir']);cfg=read(origin/'config.json');shutil.copyfile(origin/'code/signal_engine.py',signal);shutil.copyfile(origin/'data_bridge.yaml',run/'data_bridge.yaml')
            if key.startswith('source_'):
                shutil.copyfile(prepared['source_bridge'],run/'data_bridge.yaml');cfg['research_quote_profile']='US_COMMON_MIN_QUOTE_REFERENCE_2011_20260930'
        a=call(SdmRegisterTool(),artifact_type='strategy',name=title,universe='equity_us',hypothesis_id=hid,signal_engine_path=str(signal),signal_definition='Unchanged original source/control'if not technical else'Engineering quotegridfixture',entry_rules='Priorclose nativeunitintents'if technical else'ByteexactpriorSignalEngine',exit_rules='Original source/control and explicit quotegrid reference',position_sizing='Original cash/fees/whole-share contract',intended_use='ENGINEERING_ONLY'if technical else'Historical research only',limitations='No broker receipt/live authorization;unsupported events remainUNKNOWN')['artifact']
        cfg.update(artifact_id=a['id'],bench_type='initial');save(run/'config.json',cfg);os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
        result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result)
        row=dict(key=key,technical_fixture=technical,source_strategy=key.startswith('source_'),source_target_eligible=False,run_dir=str(run),artifact_id=a['id'],hypothesis_id=hid,status=result.get('status'),bench=result.get('bench_record'))
        if result.get('status')=='ok':call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes='Native full lifecycle,Explicit quote-reference scenario,no strategy threshold rescue')
        benches=[asdict(b)for b in get_store().get_bench_history(a['id'])];save(run/'bench_readback.json',benches);row['actual_bench_rows']=len(benches);call(SdmStatusTool(),action='detail',artifact_id=a['id']);call(SdmStatusTool(),action='disable',artifact_id=a['id'],reason='Research only;retain failures and UNKNOWN;no promotion')
        if result.get('status')=='ok':
            assert result['bench_record']['status']=='recorded'and len(benches)==1
            art=run/'artifacts'
            if technical:
                fills=[json.loads(line)for line in(art/'fills.jsonl').read_text().splitlines()];assert len(fills)==4
                assert [f['signed_quantity']for f in fills]==[1000.,100.,-1000.,-100.]
                row.update(reference_entries=2,reference_exits=2,native_fills=4,source_return_evidence=False)
            else:
                nav=pd.read_csv(art/'equity.csv',float_precision='round_trip').equity.to_numpy();begin=pd.Timestamp(cfg['evaluation_start_date']);end=pd.Timestamp(cfg['end_date'])
                row.update(calendar_cagr=float((nav[-1]/10000)**(365.25/(end-begin).days)-1),max_drawdown=float((nav/np.maximum.accumulate(np.r_[10000,nav])[1:]-1).min()))
                if key.startswith('baseline_'):
                    files=['equity.csv','positions.csv','target_positions.csv','fills.jsonl','trades.csv','cash_account_journal.json','corporate_action_journal.json'];assert all(sha(art/f)==sha(origin/'artifacts'/f)for f in files);row.update(prior_run=str(origin),exact_financial_files=files)
        else:
            assert row['source_strategy']and not benches;row.update(calendar_cagr=None,max_drawdown=None,full_window_return_evidence='UNKNOWN')
        results.append(row);save(out/'accounts.json',results);print('DONE',key,row['status'],row.get('calendar_cagr'),flush=True)
    for p,h in {**hashes,**dependencies}.items():assert sha(p)==h,p
    with sqlite3.connect(out/'strategy_store.db')as db:assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==6
    save(out/'completion.json',dict(predeclared_attempts=6,native_successes=sum(r['status']=='ok'for r in results),actual_bench_rows=sum(r['actual_bench_rows']for r in results),new_factor_analysis_calls=0,goal_complete=False,orders=0,services_changed=False))
    print('NATIVE_QUOTE_REFERENCE_COMPLETE',flush=True)

if __name__=='__main__':main()
