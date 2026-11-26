"""Actual native lifecycle:two synthetic fixtures and two unchanged controls."""
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,shutil,sqlite3
import pandas as pd
import yaml

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')

SIGNAL='''import pandas as pd
class SignalEngine:
    def generate(self,data_map):return {s:pd.Series(0.,index=f.index)for s,f in data_map.items()}
    def plan_cash_day_orders(self,bars,state,timestamp):
        day=str(timestamp.date())
        def order(identifier,symbol,quantity,price,maximum=4,**kw):
            return dict(id=identifier,kind='unit_ladder',symbol=symbol,quantity=quantity,price=price,max_units=maximum,step_distance=5.,protective_distance=20.,stop_raise_distance=5.,metadata={},**kw)
        if state['bootstrap']:
            return [order('A-entry','A.US',2,105.),order('B-untouched','B.US',1,200.,1)]
        if day=='2021-03-01':
            held=state['positions']['A.US'];return [order('A-gap-add','A.US',2,held['campaign']['last_fill']+5.,campaign_id=held['campaign']['id'])]
        if day=='2021-03-02':return [order('B-entry','B.US',10,100.,1)]
        if day=='2021-03-03':return [order('C-modeled','C.US',1,50.,2,intraday_ordering='adds_then_stops')]
        return []
'''

def main():
    out=HERE/'runtime';out.mkdir(exist_ok=False)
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
    refs=read(HERE.parent/'hrp_allocation_native_20261113_v1/results.json')['accounts'][:2]
    owners=[ROOT/p for p in ['agent/backtest/engines/cash_day_orders.py','agent/backtest/engines/cash_day_orders.md','agent/backtest/engines/cash_unit_orders.py','agent/backtest/engines/cash_unit_orders.md','agent/tests/test_cash_unit_orders.py','agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/engines/us_cash_account.py','agent/backtest/runner.py','agent/src/tools/backtest_tool.py','agent/src/tools/autopilot_tool.py','agent/tests/test_cash_day_buy_stop.py','agent/tests/test_cash_day_orders.py','agent/tests/test_cash_day_open.py','agent/tests/test_cash_day_integral_split.py','agent/tests/test_global_equity_engine.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners+=list(HERE.glob('*.py'))+[HERE/n for n in ['protocol.json','test_receipt.json','tests_final.log','tests_final.log']]
    hashes={str(p):sha(p)for p in owners}
    deps={}
    for ref in refs:
        prior=Path(ref['run_dir'])
        for file in [prior/'config.json',prior/'data_bridge.yaml',prior/'code/signal_engine.py']:
            deps[str(file)]=sha(file)
        for row in yaml.safe_load((prior/'data_bridge.yaml').read_text())['sources']:deps[row['path']]=sha(row['path'])
        for file in (prior/'artifacts').iterdir():
            if file.is_file()and not file.name.startswith('ohlcv_'):deps[str(file)]=sha(file)
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=hashes,input_hashes=deps,stock_strategy_expansion=False,new_Turtle_accounts=0))
    for p in owners:
        dest=HERE/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    dates=pd.bdate_range('2021-02-26',periods=9);sources=[]
    for symbol in ['A.US','B.US','C.US']:
        f=pd.DataFrame(dict(open=100.,high=110.,low=95.,close=100.,volume=100000.),index=dates);f.index.name='date'
        if symbol=='A.US':
            f.loc['2021-03-01',['open','high','low','close']]=[104.,106.,103.,105.]
            f.loc['2021-03-02',['open','high','low','close']]=[130.,140.,128.,136.]
            f.loc['2021-03-03',['open','high','low','close']]=[120.,125.,112.,120.]
            f.loc['2021-03-04',['open','high','low','close']]=[80.,90.,75.,80.]
        if symbol=='B.US':f.loc['2021-03-04',['open','high','low','close']]=[100.,105.,75.,95.]
        if symbol=='C.US':f[['open','high','low','close']]=[45.,70.,25.,45.]
        file=out/(symbol+'.csv');f.to_csv(file);sources.append(dict(symbol=symbol,path=str(file),format='csv'))
    bridge=out/'fixture_bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=sources)))
    receipts=[];results=[]
    def call(tool,**kwargs):
        r=json.loads(tool.execute(**kwargs));receipts.append(dict(tool=tool.name,arguments=kwargs,result=r));save(out/'tool_receipts.json',receipts)
        assert r['status']=='ok',r;return r
    cases=[dict(key='technical_standard',scale=1),dict(key='technical_stress',scale=2)]+[dict(key='baseline_'+r['cost'],reference=r)for r in refs]
    for case in cases:
        assert shutil.disk_usage(HERE).free>1024**3
        key=case['key'];technical='reference'not in case
        print('START',key,flush=True)
        h=call(CreateHypothesisTool(),title='ENGINEERING_ONLY_'+key+'_'+HERE.name,universe='equity_us',status='testing',thesis='Native filled-unit ladders/stops and unchanged baseline parity,not Turtle strategy economics',signal_definition='Synthetic predeclared triggers/protection or exact prior baseline',data_sources=['local'],skills=['strategy-dev-manager'],invalidation_notes='No new alpha or Turtle returns;original50/25goal remains')
        hid=h['hypothesis']['hypothesis_id']
        generated=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date='2021-02-26'if technical else'2023-04-03',end_date='2021-03-10'if technical else'2026-09-30');run=Path(generated['run_dir'])
        call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run));signal=run/'code/signal_engine.py'
        if technical:
            signal.write_text(SIGNAL);config=dict(codes=['A.US','B.US','C.US'],start_date='2021-02-26',evaluation_start_date='2021-03-01',end_date='2021-03-10',source='local',interval='1D',initial_cash=2000.,leverage=1.,position_adjustment='hold',us_cash_account=True,us_whole_shares=True,us_complete_buy_allocation=True,us_cash_day_orders=True,us_cash_day_units=True,us_commission=.003*case['scale'],us_minimum_fee=1.*case['scale'],slippage_us=.001*case['scale'],us_corporate_actions=[],us_settlement_dates=list(pd.bdate_range('2021-02-01','2021-05-01').strftime('%Y-%m-%d')),research_fixture_only=True)
            shutil.copyfile(bridge,run/'data_bridge.yaml')
        else:
            prior=Path(case['reference']['run_dir']);shutil.copyfile(prior/'code/signal_engine.py',signal);config=read(prior/'config.json');shutil.copyfile(prior/'data_bridge.yaml',run/'data_bridge.yaml')
            assert not config.get('us_cash_day_orders',False)
        artifact=call(SdmRegisterTool(),artifact_type='strategy',name='ENGINEERING_ONLY_'+key+'_'+HERE.name,universe='equity_us',hypothesis_id=hid,signal_engine_path=str(signal),signal_definition='Native engine technical fixture or exact baseline control',entry_rules='Predeclared synthetic stop entries'if technical else'Unchanged original',exit_rules='Native protective stops and terminal accounting',position_sizing='Known test quantities/budgets'if technical else'Unchanged original',intended_use='ENGINEERING_ONLY_NOT_NEW_STRATEGY_RETURN',limitations='Synthetic prices or existing baseline,no new alpha claim')['artifact']
        config.update(artifact_id=artifact['id'],bench_type='initial');save(run/'config.json',config);os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
        result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result)
        assert result['status']=='ok'and result['bench_record']['status']=='recorded',result
        call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes='Mechanical verification;not a source strategy account')
        benches=[asdict(b)for b in get_store().get_bench_history(artifact['id'])];assert len(benches)==1 and benches[0]['bench_type']=='initial'
        save(run/'bench_readback.json',benches);call(SdmStatusTool(),action='detail',artifact_id=artifact['id']);call(SdmStatusTool(),action='disable',artifact_id=artifact['id'],reason='Engineering verification or original baseline control,not candidate promotion')
        art=run/'artifacts';row=dict(key=key,run_dir=str(run),artifact_id=artifact['id'],hypothesis_id=hid,actual_initial_bench_rows=1,technical_fixture=technical)
        if technical:
            fills=[json.loads(s)for s in (art/'fills.jsonl').read_text().splitlines()]
            assert len(fills)==12,[(f['symbol'],f['action'],f['timestamp'],f['signed_quantity'])for f in fills]
            assert sum(f['action']=='increase'for f in fills)==3
            assert sum(f['action']=='reduce'for f in fills)==3
            expected=2000.-sum(f['signed_quantity']*f['execution_price']+f['fee']for f in fills)
            equity=pd.read_csv(art/'equity.csv');assert abs(equity.equity.iloc[-1]-expected)<1e-9
            journal=read(art/'cash_day_orders.json');cash=read(art/'cash_account_journal.json');assert min(x['available_cash']for x in cash)>=0
            additions=[x for x in journal if x['event']=='unit_add'];assert len(additions)==6
            assert sorted(x['unit']['quantity']for x in additions)==[1,1,2,2,2,10]
            row.update(native_fills=len(fills),native_units=len(additions),independent_terminal_cash=expected,source_return_evidence=False)
        else:
            prior=Path(case['reference']['run_dir']);files=['equity.csv','positions.csv','target_positions.csv','fills.jsonl','trades.csv','cash_account_journal.json','corporate_action_journal.json']
            assert all(sha(art/f)==sha(prior/'artifacts'/f)for f in files)
            row.update(prior_run=str(prior),exact_original_financial_files=files,original_calendar_cagr=case['reference']['calendar_cagr'],original_max_drawdown=case['reference']['max_drawdown'])
        results.append(row);save(HERE/'native_results.json',dict(status='in_progress',cases=results,goal_complete=False));print('DONE',key,flush=True)
    with sqlite3.connect(out/'strategy_store.db')as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==4
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0]==4
    for path,h in {**hashes,**deps}.items():assert sha(path)==h,path
    save(HERE/'native_results.json',dict(status='complete',cases=results,actual_technical_accounts=2,actual_baseline_control_accounts=2,actual_initial_benches=4,new_Turtle_strategy_accounts=0,new_factor_analysis_calls=0,new_alpha_return_evidence=False,goal_complete=False,production_eligible=False,orders=0,services_changed=False))
    print('NATIVE_UNIT_LADDER_AND_BASELINE_VERIFIED',len(results),flush=True)

if __name__=='__main__':main()
