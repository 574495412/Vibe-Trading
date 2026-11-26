"""Actual native hypothesis/config/SignalEngine/backtest/link/SQLite chain."""
from datetime import datetime,timezone
from dataclasses import asdict
from pathlib import Path
import ast,hashlib,json,os,shutil,sqlite3
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    frozen=read(HERE/'implementation_freeze.json')
    correction=read(HERE/'implementation_correction_v2.json')if(HERE/'implementation_correction_v2.json').exists()else None
    if correction:
        for p,h in correction['corrected_owner_hashes'].items():
            assert frozen['owner_hashes'][p]==correction['previous_owner_hashes'][p]
            frozen['owner_hashes'][p]=h
    for group in ['owner_hashes','input_hashes']:
        for p,h in frozen[group].items():assert sha(p)==h,p
    protocol=read(HERE/'protocol.json');prep=read(HERE/'prepared.json')
    out=HERE/'runtime';out.mkdir(exist_ok=bool(correction))
    assert not(HERE/'native_results.json').exists(),'Do not repeat terminal experiments'
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(ROOT),VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(out/'matplotlib'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool,ScaffoldSignalEngineTool,LinkAutopilotBacktestTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
    receipts=read(out/'tool_receipts.json')if correction else []
    results=read(HERE/'recovered_accounts_v2.json')if correction else []
    immutable={};links=read(HERE/'storage_links.json')if(HERE/'storage_links.json').exists()else []
    if correction:print('RESUMING_RECORDED_CASES_WITHOUT_RERUN',[r['key']for r in results],flush=True)
    for ref in protocol['baseline_references']:
        for p in (Path(ref['run_dir'])/'artifacts').glob('ohlcv_*.csv'):immutable[sha(p)]=p
    def call(tool,**kwargs):
        result=json.loads(tool.execute(**kwargs));receipts.append(dict(tool=tool.name,arguments=kwargs,result=result));save(out/'tool_receipts.json',receipts)
        if result.get('status')!='ok':raise RuntimeError(result)
        return result
    for policy,definition in protocol['policies'].items():
        for cost in protocol['costs']:
            assert shutil.disk_usage(HERE).free>1024**3,'Maintain1GiBfree'
            key=policy+'_'+cost;ref=next(r for r in protocol['baseline_references']if r['cost']==cost);prior=Path(ref['run_dir']);base=read(prior/'config.json')
            if any(r['key']==key for r in results):continue
            row=dict(key=key,policy=policy,cost=cost,complete=False,actual_initial_bench_rows=0);artifact=None
            print('START',key,flush=True)
            try:
                h=call(CreateHypothesisTool(),title=HERE.name+'_'+key,universe='equity_us',status='testing',thesis=definition,
                    signal_definition='Frozen FOMC-cycle/native stock-basket adaptation;original financial contract',data_sources=['local'],skills=['strategy-dev-manager','macro-analysis','event-driven'],
                    invalidation_notes='Observed history only;source close/ETF replication not claimed;no retuning after results')
                hid=h['hypothesis']['hypothesis_id'];row['hypothesis_id']=hid
                generated=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date=base['start_date'],end_date=base['end_date']);run=Path(generated['run_dir']);row['run_dir']=str(run)
                call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run));signal=run/'code/signal_engine.py'
                if policy=='baseline':shutil.copyfile(prior/'code/signal_engine.py',signal)
                else:
                    text=(HERE/'signal_engine.py').read_text()
                    text=text.replace("POLICY='cycle_blend'",f'POLICY={policy!r}').replace('MONTHLY={}',f"MONTHLY={prep['monthly']!r}").replace('SCHEDULE={}',f"SCHEDULE={prep['schedules'][policy]!r}")
                    ast.parse(text);signal.write_text(text)
                artifact=call(SdmRegisterTool(),artifact_type='strategy',name=HERE.name+'_'+key,hypothesis_id=hid,universe='equity_us',
                    source_url='https://github.com/returnandrisk/r-code/tree/'+protocol['source_commit'],signal_engine_path=str(signal),signal_definition=definition,
                    entry_rules='Prior completed close;native nextopen;original monthly stock selection and declared cycle resizes',exit_rules='Native target reductions/actions/terminal close',
                    position_sizing='Frozen original budget and cycle sleeve;unlevered funded cash/whole shares',intended_use='Historical research only',limitations='Not original ETF/excessreturn/closefill replication;not independent OOS;preserve unknowns')['artifact'];row['artifact_id']=artifact['id']
                config=dict(base,artifact_id=artifact['id'],bench_type='initial')
                if policy!='baseline':config.update(rebalance_mask=prep['expanded_executions'],research_selector_state_trace=True)
                save(run/'config.json',config);shutil.copyfile(prior/'data_bridge.yaml',run/'data_bridge.yaml');os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
                result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result);row['native_status']=result.get('status');row['native_error']=result.get('error')
                if result.get('status')!='ok':
                    row.update(economic_status='UNKNOWN_native_run_failed',calendar_cagr=None,max_drawdown=None)
                else:
                    assert result['bench_record']['status']=='recorded',result
                    call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes='Frozen full-window native FOMC-cycle adaptation;preserve no-retuning and source limits')
                    benches=[asdict(b)for b in get_store().get_bench_history(artifact['id'])];save(run/'bench_readback.json',benches)
                    assert len(benches)==1 and benches[0]['bench_type']=='initial';row['actual_initial_bench_rows']=1
                    call(SdmStatusTool(),action='detail',artifact_id=artifact['id'])
                    assert read(run/'state.json')['status']=='success'
                    nav=pd.read_csv(run/'artifacts/equity.csv');days=(pd.Timestamp(config['end_date'])-pd.Timestamp(config['evaluation_start_date'])).days
                    values=np.r_[config['initial_cash'],nav.equity.to_numpy(float)]
                    cagr=(values[-1]/config['initial_cash'])**(365.25/days)-1;dd=float((values/np.maximum.accumulate(values)-1).min())
                    row.update(complete=True,economic_status='completed_native_research',calendar_cagr=float(cagr),max_drawdown=dd,equity_rows=len(nav),meets_50_25=bool(cagr>=.5 and dd>=-.25))
                    if policy=='baseline':
                        financial=['equity.csv','positions.csv','target_positions.csv','fills.jsonl','trades.csv','cash_account_journal.json','corporate_action_journal.json']
                        for name in financial:assert sha(run/'artifacts'/name)==sha(prior/'artifacts'/name),name
                        row['prior_seven_financial_files_exact']=True
                # Content-identical immutable OHLC exports can share disk in
                # completed runs;never touch primary financial evidence.
                for p in (run/'artifacts').glob('ohlcv_*.csv'):
                    digest=sha(p);old=immutable.get(digest)
                    if old is not None:
                        assert p.read_bytes()==old.read_bytes();temporary=p.with_suffix('.native_dedup');os.link(old,temporary);os.replace(temporary,p)
                        links.append(dict(path=str(p),source=str(old),sha256=digest))
                    else:immutable[digest]=p
            except Exception as exc:
                row.update(economic_status='UNKNOWN_native_or_validation_failure',error=repr(exc))
            finally:
                if artifact is not None:call(SdmStatusTool(),action='disable',artifact_id=artifact['id'],reason='Frozen historical research only;no live promotion')
                results.append(row);save(HERE/'native_progress.json',results);save(HERE/'storage_links.json',links)
                print('DONE',key,row['economic_status'],row.get('calendar_cagr'),row.get('max_drawdown'),flush=True)
    for group in ['owner_hashes','input_hashes']:
        for p,h in frozen[group].items():assert sha(p)==h,p
    con=sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True)
    benches=con.execute('SELECT artifact_id,bench_type,run_dir FROM bench_history').fetchall();disabled=con.execute("SELECT count(*) FROM artifacts WHERE status='disabled'").fetchone()[0];con.close()
    assert len(results)==10 and disabled==10 and len(benches)==sum(r['actual_initial_bench_rows']for r in results)
    save(HERE/'native_results.json',dict(status='all_frozen_attempts_terminal',attempts=10,actual_completed_accounts=sum(r['complete']for r in results),actual_initial_benches=len(benches),isolated_disabled_artifacts=disabled,accounts=results,
        new_factor_analysis_calls=0,independent_OOS=False,goal_complete=False,production_eligible=False,orders=0,services_changed=False))
    print('FROZEN_NATIVE_ATTEMPTS_TERMINAL',len(results),len(benches),flush=True)

if __name__=='__main__':main()
