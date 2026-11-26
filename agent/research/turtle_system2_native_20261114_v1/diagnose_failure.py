"""One post-failure native diagnostic clone;wrapper only captures then rethrows."""
from pathlib import Path
from dataclasses import asdict
from datetime import datetime,timezone
import json,os,hashlib,shutil

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')

WRAPPER='''
import json
from pathlib import Path
from dataclasses import asdict
from backtest.engines.cash_unit_orders import CashUnitOrders
_source_execute = CashUnitOrders.execute
def _diagnostic_execute(self,timestamp):
    try:
        return _source_execute(self,timestamp)
    except Exception as exc:
        engine=self.engine
        context=dict(timestamp=timestamp.isoformat(),exception=type(exc).__name__+':'+str(exc),
            books=self.books,positions={s:asdict(p)for s,p in engine.positions.items()},
            current_actions=[r for r in engine._cash_events if r['date']==str(timestamp.date())],
            pending=self.pending,actual_fill_count=len(engine.fill_records),
            actual_fills=[asdict(f)for f in engine.fill_records])
        Path(__file__).resolve().parents[1].joinpath('failure_context.json').write_text(json.dumps(context,indent=2,default=str,allow_nan=False)+'\\n')
        raise
CashUnitOrders.execute = _diagnostic_execute
'''

def main():
    out=HERE/'runtime';assert not(HERE/'diagnostic_results.json').exists()
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(out/'matplotlib'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool,ScaffoldSignalEngineTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
    rows=read(out/'accounts.json');source=next(r for r in rows if r['key']=='source_standard');assert source['status']=='error'
    prior=Path(source['run_dir']);receipts=[]
    def call(tool,**kw):
        r=json.loads(tool.execute(**kw));receipts.append(dict(tool=tool.name,arguments=kw,result=r));save(HERE/'diagnostic_tool_receipts.json',receipts);assert r['status']=='ok',r;return r
    h=call(CreateHypothesisTool(),title='ENGINEERING_FAILURE_CONTEXT_'+HERE.name,universe='equity_us',status='testing',thesis='Reproduce original failed native source,only capture exact exception context',signal_definition='Exact source plus wrapper that calls original execution once and rethrows',data_sources=['local'],skills=['strategy-dev-manager'],invalidation_notes='No independent strategy or fullwindow return evidence')
    hid=h['hypothesis']['hypothesis_id'];g=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date='2023-03-31',end_date='2026-09-30');run=Path(g['run_dir']);call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run))
    signal=run/'code/signal_engine.py';signal.write_text((prior/'code/signal_engine.py').read_text()+WRAPPER)
    a=call(SdmRegisterTool(),artifact_type='strategy',name='ENGINEERING_FAILURE_CONTEXT_'+HERE.name,universe='equity_us',hypothesis_id=hid,signal_engine_path=str(signal),signal_definition='Exact failed source plus observation-only exception wrapper',entry_rules='Unchanged original source',exit_rules='Unchanged original source',position_sizing='Unchanged original source',intended_use='ENGINEERING_FAILURE_DIAGNOSIS_ONLY',limitations='Retained failed full-window attempt;not performance evidence')['artifact']
    cfg=read(prior/'config.json');cfg.update(artifact_id=a['id'],bench_type='initial');save(run/'config.json',cfg);shutil.copyfile(prior/'data_bridge.yaml',run/'data_bridge.yaml');os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
    freeze=read(HERE/'execution_freeze_v2.json')
    save(HERE/'diagnostic_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),source_failure_run=str(prior),source_config_sha256=sha(prior/'config.json'),source_signal_sha256=sha(prior/'code/signal_engine.py'),diagnostic_signal_sha256=sha(signal),diagnostic_script_sha256=sha(__file__),native_owner_hashes=freeze['owner_hashes'],before_reproduction=True,financial_rules_unchanged=True))
    result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result)
    benches=[asdict(b)for b in get_store().get_bench_history(a['id'])];save(run/'bench_readback.json',benches);call(SdmStatusTool(),action='disable',artifact_id=a['id'],reason='Failure context only,not independent strategy or return evidence')
    assert result['status']=='error'and not benches and(run/'failure_context.json').exists()
    context=read(run/'failure_context.json')
    for p,h in freeze['owner_hashes'].items():assert sha(p)==h,p
    save(HERE/'diagnostic_results.json',dict(status='complete_failure_context',run_dir=str(run),artifact_id=a['id'],hypothesis_id=hid,actual_bench_rows=0,failure_timestamp=context['timestamp'],exception=context['exception'],actual_native_prefix_fills=context['actual_fill_count'],current_actions=context['current_actions'],source_strategy_accounts_added=0,account_CAGR=None,account_max_drawdown=None,goal_complete=False))
    print(json.dumps(read(HERE/'diagnostic_results.json')),flush=True)

if __name__=='__main__':main()
