"""Actual native technical/control/source lifecycle;no external return engine."""
from pathlib import Path
from datetime import datetime,timezone
from dataclasses import asdict
import ast,hashlib,json,os,shutil,sqlite3
import numpy as np
import pandas as pd
import yaml

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')

SIGNAL='''import pandas as pd
class SignalEngine:
    def generate(self,data_map):return {s:pd.Series(0.,index=f.index)for s,f in data_map.items()}
    def plan_cash_day_orders(self,bars,state,timestamp):
        day=str(timestamp.date())
        def order(identifier,symbol,quantity,price,maximum=2):
            return dict(id=identifier,kind='unit_ladder',symbol=symbol,quantity=quantity,price=price,max_units=maximum,step_distance=2.5,protective_distance=10.,stop_raise_distance=2.5,metadata={})
        if state['bootstrap']:return [order('A-entry','A.US',4,50.)]
        if day=='2025-08-27':
            p=state['positions']['A.US']
            add=order('A-stale-add','A.US',4,p['campaign']['last_fill']+2.5);add['campaign_id']=p['campaign']['id']
            return [add,dict(id='A-stale-exit',kind='unit_exit',symbol='A.US',campaign_id=p['campaign']['id'],mode='stop',price=40.),order('B-new','B.US',50,25.,1)]
        return []
'''

def main():
    out=HERE/'runtime';out.mkdir(exist_ok=False)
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
    dependencies={str(prior_study/'evidence_manifest.json'):sha(prior_study/'evidence_manifest.json')}
    for p,h in read(prior_study/'evidence_manifest.json')['files'].items():assert sha(p)==h,p;dependencies[p]=h
    for row in prior:
        run=Path(row['run_dir']);bridge=yaml.safe_load((run/'data_bridge.yaml').read_text())
        for entry in bridge['sources']:dependencies[entry['path']]=sha(entry['path'])
    owners=[ROOT/p for p in ['agent/backtest/engines/cash_unit_orders.py','agent/backtest/engines/cash_day_orders.py','agent/backtest/engines/cash_unit_cash_merger.md','agent/backtest/engines/us_cash_account.py','agent/backtest/engines/known_cash_merger.py','agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/runner.py','agent/src/quantlib/turtle_system2.py','agent/tests/test_cash_unit_known_cash_merger.py','agent/tests/test_known_cash_merger.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners+=list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'tests_final.log'];hashes={str(p):sha(p)for p in owners}
    ast.parse(SIGNAL)
    for row in prior:ast.parse((Path(row['run_dir'])/'code/signal_engine.py').read_text())
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=hashes,input_hashes=dependencies,before_all_new_native_accounts=True,source_strategy_rules_unchanged=True))
    for p in owners:
        dest=HERE/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    dates=pd.bdate_range('2025-08-20','2025-09-03');sources=[]
    for symbol in ['A.US','B.US']:
        ix=dates[dates<'2025-08-28']if symbol=='A.US'else dates
        frame=pd.DataFrame(dict(open=50.,high=53.,low=49.,close=51.,volume=1000000.),index=ix)
        if symbol=='B.US':frame[['open','high','low','close']]=[25.,26.,24.,25.]
        frame.index.name='date';path=out/(symbol+'.csv');frame.to_csv(path);sources.append(dict(symbol=symbol,path=str(path),format='csv'))
    bridge=out/'technical_bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=sources)))
    event=dict(symbol='A.US',kind='merger',date='2025-08-28',legal_date='2025-08-28',last_trade_date='2025-08-27',amount=63.5,source='synthetic-engineering-fixture',completion_source='synthetic-engineering-fixture',cash_amount_source='synthetic-engineering-fixture',us_known_cash_merger_contract=True,cash_entitlement_id='A-20250828-cash',cash_currency='USD',completion_confirmed=True,payment_status='unconfirmed',pay_date=None,completion_available_at='2025-08-28T12:00:00+00:00',availability_source='synthetic-clock',availability_model='explicitsyntheticfixture')
    receipts=[];results=[]
    def call(tool,**kw):
        value=json.loads(tool.execute(**kw));receipts.append(dict(tool=tool.name,arguments=kw,result=value));save(out/'tool_receipts.json',receipts);assert value['status']=='ok',value;return value
    for key in protocol['predeclared_cases']:
        assert shutil.disk_usage(HERE).free>1024**3
        technical=key.startswith('technical_');cost=key.rsplit('_',1)[1];scale=1 if cost=='standard' else 2
        print('START',key,flush=True)
        title=('ENGINEERING_ONLY_'if technical else'')+key+'_'+HERE.name
        h=call(CreateHypothesisTool(),title=title,universe='equity_us',status='testing',thesis='Native claim/unit custody fixture'if technical else'Unchanged source strategy or original baseline after custody integration',signal_definition='Exact prior source rules,inputs,fees and window;only native known-cash-claim retirement enabled'if not technical else'Predeclared synthetic units and native unpaid principal',data_sources=['local'],skills=['strategy-dev-manager'],invalidation_notes='Retain all failures and UNKNOWN;no production,rule/window/pool/cost rescue')
        hid=h['hypothesis']['hypothesis_id'];g=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date='2025-08-20'if technical else'2023-03-31',end_date='2025-09-03'if technical else'2026-09-30');run=Path(g['run_dir']);call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run));signal=run/'code/signal_engine.py'
        if technical:
            signal.write_text(SIGNAL);cfg=dict(codes=['A.US','B.US'],start_date='2025-08-20',evaluation_start_date='2025-08-21',end_date='2025-09-03',source='local',interval='1D',initial_cash=1000.,leverage=1,position_adjustment='hold',us_cash_account=True,us_whole_shares=True,us_complete_buy_allocation=True,us_cash_day_orders=True,us_cash_day_units=True,us_cash_unit_split_rebase=True,us_cash_unit_known_cash_merger_retirement=True,us_commission=.003*scale,us_minimum_fee=scale,slippage_us=.001*scale,us_corporate_actions=[event],us_settlement_dates=list(pd.bdate_range('2025-08-01','2025-10-01').strftime('%Y-%m-%d')),research_fixture_only=True)
            shutil.copyfile(bridge,run/'data_bridge.yaml')
        else:
            old=next(r for r in prior if r['key']==key);origin=Path(old['run_dir']);cfg=read(origin/'config.json');shutil.copyfile(origin/'code/signal_engine.py',signal);shutil.copyfile(origin/'data_bridge.yaml',run/'data_bridge.yaml')
            if key.startswith('source_'):cfg['us_cash_unit_known_cash_merger_retirement']=True
        a=call(SdmRegisterTool(),artifact_type='strategy',name=title,universe='equity_us',hypothesis_id=hid,signal_engine_path=str(signal),signal_definition='Unchanged original source/control'if not technical else'Engineering custodyfixture',entry_rules='Priorclose nativeunitintents'if technical else'ByteexactpriorSignalEngine',exit_rules='Original source/control and nativeclaimcustody',position_sizing='Original cash/fees/whole-share contract',intended_use='ENGINEERING_ONLY'if technical else'Historical research only',limitations='No broker receipt/live authorization;unsupported events remainUNKNOWN')['artifact']
        cfg.update(artifact_id=a['id'],bench_type='initial');save(run/'config.json',cfg);os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
        result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result)
        row=dict(key=key,technical_fixture=technical,source_strategy=key.startswith('source_'),run_dir=str(run),artifact_id=a['id'],hypothesis_id=hid,status=result.get('status'),bench=result.get('bench_record'))
        if result.get('status')=='ok':call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes='Native full lifecycle,custody extension only,no strategy rule rescue')
        benches=[asdict(b)for b in get_store().get_bench_history(a['id'])];save(run/'bench_readback.json',benches);row['actual_bench_rows']=len(benches);call(SdmStatusTool(),action='detail',artifact_id=a['id']);call(SdmStatusTool(),action='disable',artifact_id=a['id'],reason='Research only;retain failures and UNKNOWN;no promotion')
        if result.get('status')=='ok':
            assert result['bench_record']['status']=='recorded'and len(benches)==1
            art=run/'artifacts'
            if technical:
                journal=read(art/'cash_day_orders.json');retired=[r for r in journal if r['event']=='unit_known_cash_merger_retirement'];assert len(retired)==1 and retired[0]['native_claim']['parent_quantity']==8
                row.update(retired_unit_quantity=8,unpaid_principal=508.,source_return_evidence=False)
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
    print('NATIVE_CASH_CLAIM_CUSTODY_COMPLETE',flush=True)

if __name__=='__main__':main()
