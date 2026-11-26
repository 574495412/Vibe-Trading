"""Six real native cash-equity accounts; all source and budget limits retained."""
from datetime import datetime,timezone
from dataclasses import asdict
from pathlib import Path
import ast,json,os,re,shutil,sqlite3,time,traceback
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha


def main():
    assert not (HERE/'native_results.json').exists()
    p=read(HERE/'protocol.json');prep=read(HERE/'prepared.json')
    assert prep['input_admitted'] and prep['known_decisions']==42
    audit=read(HERE/'independent_state_audit_preaccount.json')
    assert audit['status']=='passed_source_states_native_pending' and audit['checks_failed']==0
    assert sha(prep['schedules_path'])==prep['schedules_sha256']
    assert sha(prep['states_path'])==prep['states_sha256']
    schedules=read(prep['schedules_path'])
    frozen=read(HERE/'input_implementation_freeze.json')
    for path,digest in frozen['owners'].items():assert sha(path)==digest,path
    for spec in p['inputs'].values():assert sha(spec['path'])==spec['sha256']
    for path,digest in p['original14financial_files_exact'].items():assert sha(path)==digest
    stock_inputs=read(ROOT/'agent/research/us_momrev_bridge_native_20261113_v2/runtime/inputs_recent/prepared.json')['markets']['US']['input_hashes']
    for path,digest in stock_inputs.items():assert sha(path)==digest,path
    files=list((ROOT/'agent/backtest/engines').glob('*.py'))+list((ROOT/'agent/src/strategy_store').rglob('*.py'))
    files += [ROOT/part for part in [
        'agent/backtest/loaders/local_loader.py','agent/backtest/loaders/cboe_vix.py',
        'agent/backtest/loaders/monthly_variance_gap.py','agent/src/tools/backtest_tool.py',
        'agent/src/tools/autopilot_tool.py','agent/src/tools/hypothesis_tool.py',
        'agent/src/tools/sdm_register_tool.py','agent/src/tools/sdm_status_tool.py',
        'agent/src/skills/strategy-dev-manager/SKILL.md','agent/src/skills/macro-analysis/SKILL.md',
        'agent/backtest/runner.py','agent/src/core/runner.py']]
    files += [HERE/name for name in ['run_native.py','signal_engine.py','common.py','protocol.json',
        'prepared.json','test_receipt.json','independent_state_audit_preaccount.json',
        'runtime/exposure_schedules.json','runtime/monthly_states.csv']]
    owners={**frozen['owners'],**{str(q):sha(q) for q in files}}
    save(HERE/'execution_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        before_actual_new_accounts=True,owners=owners,stock_inputs=stock_inputs,signal_inputs=p['inputs']))
    out=HERE/'runtime/accounts';out.mkdir(parents=True,exist_ok=False)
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
    template=(HERE/'signal_engine.py').read_text();receipts=[];results=[];links=[];immutable={}
    for parent in p['baseline_runs'].values():
        for file in (Path(parent)/'artifacts').glob('ohlcv_*.csv'):immutable[sha(file)]=file
    def call(tool,**kwargs):
        response=json.loads(tool.execute(**kwargs));receipts.append(dict(tool=tool.name,arguments=kwargs,result=response))
        save(out/'tool_receipts.json',receipts);assert response['status']=='ok',response
        return response
    for policy in p['policies']:
        for cost in p['costs']:
            assert shutil.disk_usage(HERE).free>p['resources']['minimum_free_bytes']
            started=time.monotonic();key=policy+'_'+cost;parent=Path(p['baseline_runs'][cost]);artifact=None
            row=dict(key=key,policy=policy,cost=cost,complete=False,actual_initial_benches=0)
            print('START_NATIVE_VARIANCE_GAP',key,flush=True)
            try:
                h=call(CreateHypothesisTool(),title=HERE.name+'_'+key,status='testing',universe='equity_us',
                    thesis='Frozen paper-inspired dailySPY/VIX variance-gap macro budget;not exactpaperVRP orshortoptions',
                    signal_definition=p['policy']+';policy='+policy,data_sources=['local'],
                    skills=['macro-analysis','strategy-dev-manager'],invalidation_notes=p['no_rescue'])
                hid=h['hypothesis']['hypothesis_id'];row['hypothesis_id']=hid
                generated=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date=p['account']['start'],end_date=p['account']['end'])
                run=Path(generated['run_dir']);row['run_dir']=str(run)
                call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run))
                code=(parent/'code/signal_engine.py').read_text() if policy=='baseline' else re.sub(
                    r'(?m)^EXPOSURE_BY_EXECUTION = .+$',f'EXPOSURE_BY_EXECUTION = {schedules[policy]!r}',template)
                ast.parse(code);signal=run/'code/signal_engine.py';signal.write_text(code)
                artifact=call(SdmRegisterTool(),artifact_type='strategy',name=HERE.name+'_'+key,hypothesis_id=hid,
                    universe='equity_us',source_url=p['source_paper']['url'],signal_engine_path=str(signal),
                    signal_definition=p['comparison']+';policy='+policy,
                    entry_rules='Original42monthlyranks andactualfundedTop10drop1,nextopen aftermodeled17:15jointavailability',
                    exit_rules='Native monthlyrebalance/actions/terminal liquidation',
                    position_sizing='OriginalA/full1/.5-1gap budget,integerstock/nativecash;SPYsignalonly',
                    intended_use='Historical research only',limitations=';'.join(p['limits']))['artifact']
                row['artifact_id']=artifact['id'];cfg=dict(read(parent/'config.json'),artifact_id=artifact['id'],bench_type='initial')
                if policy!='baseline':cfg['research_selector_state_trace']=True
                save(run/'config.json',cfg);shutil.copyfile(parent/'data_bridge.yaml',run/'data_bridge.yaml')
                os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
                response=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',response)
                benches=[asdict(b) for b in st.get_bench_history(artifact['id'])];save(run/'bench_readback.json',benches)
                row.update(native_status=response.get('status'),native_error=response.get('error'),
                    actual_initial_benches=len(benches),bench_record=response.get('bench_record'))
                if response.get('status')=='ok':
                    assert response['bench_record']['status']=='recorded' and len(benches)==1
                    call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),
                        notes='Actualnativecashaccount;dailyvarianceproxy/localriskbudget notpaperSPX/optionsreturns')
                    eq=pd.read_csv(run/'artifacts/equity.csv',index_col=0,parse_dates=True,float_precision='round_trip')
                    assert len(eq)==877 and str(eq.index[0].date())=='2023-04-03' and str(eq.index[-1].date())=='2026-09-30'
                    nav=np.r_[10000.,eq.equity.to_numpy()];cagr=float((nav[-1]/10000.)**(365.25/(eq.index[-1]-eq.index[0]).days)-1)
                    dd=float((nav/np.maximum.accumulate(nav)-1).min())
                    row.update(complete=True,calendar_cagr=cagr,max_drawdown=dd,meets_50_25=bool(cagr>=.5 and dd>=-.25))
                else:
                    assert not benches;row.update(calendar_cagr=None,max_drawdown=None,full_window_result='UNKNOWN')
                # Only the closed writer's immutable exact quote bytes may be linked.
                for file in (run/'artifacts').glob('ohlcv_*.csv'):
                    digest=sha(file);prior=immutable.get(digest)
                    if prior is not None:
                        assert file.read_bytes()==prior.read_bytes();temp=file.with_suffix('.dedup');os.link(prior,temp);os.replace(temp,file)
                        links.append(dict(path=str(file),source=str(prior),sha256=digest))
                    else:immutable[digest]=file
            except Exception as error:
                row.update(error=repr(error),traceback=traceback.format_exc(),full_window_result='UNKNOWN_native_or_validation_failure')
            finally:
                if artifact is not None:call(SdmStatusTool(),action='disable',artifact_id=artifact['id'],
                    reason='Frozen research only;source/state/account audit required,not deployment')
                row['elapsed_seconds']=time.monotonic()-started;results.append(row)
                save(HERE/'native_progress.json',results);save(HERE/'storage_links.json',links)
                print('DONE_NATIVE_VARIANCE_GAP',key,row.get('native_status'),row.get('calendar_cagr'),row.get('max_drawdown'),flush=True)
            if policy=='baseline':
                assert row['complete'],'Unchanged baseline must complete before newmacrohypothesis'
                for name,digest in p['original_financial_hashes'][cost].items():assert sha(Path(row['run_dir'])/name)==digest
    for path,digest in owners.items():assert sha(path)==digest,path
    for path,digest in p['original14financial_files_exact'].items():assert sha(path)==digest
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        counts=dict(artifacts=db.execute('SELECT count(*) FROM artifacts').fetchone()[0],
            disabled=db.execute("SELECT count(*) FROM artifacts WHERE status='disabled'").fetchone()[0],
            benches=db.execute('SELECT count(*) FROM bench_history').fetchone()[0])
    assert len(results)==counts['artifacts']==counts['disabled']==6
    assert counts['benches']==sum(r['actual_initial_benches'] for r in results)
    save(HERE/'native_results.json',dict(status='six_attempts_terminal',accounts=results,attempts=6,
        completed_accounts=sum(r['complete'] for r in results),actual_initial_benches=counts['benches'],
        counts=counts,new_Registry=0,new_FA=0,goal_complete=False,independent_OOS=False))
    print('NATIVE_VARIANCE_GAP_COHORT_TERMINAL',counts,flush=True)


if __name__=='__main__':main()
