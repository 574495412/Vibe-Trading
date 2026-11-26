"""Actual hypothesis/config/SignalEngine/backtest/link/SQLite account chain."""
from datetime import datetime,timezone
from dataclasses import asdict
from pathlib import Path
import ast,hashlib,json,os,shutil,sqlite3
import yaml
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    frozen=read(HERE/'implementation_freeze.json')
    for group in ['owner_hashes','input_hashes']:
        for name,h in frozen[group].items():assert sha(name)==h,name
    p=read(HERE/'protocol.json')
    assert not(HERE/'native_results.json').exists()
    out=HERE/'runtime/accounts';out.mkdir(exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(ROOT),VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(out/'matplotlib'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool,ScaffoldSignalEngineTool,LinkAutopilotBacktestTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    st=get_store();assert st.db_path.resolve()==(out/'strategy_store.db').resolve()
    receipts=[];results=[];immutable={};links=[]
    for run in list(p['baseline_runs'].values()) + [a['run_dir'] for a in read(Path(p['prior_study'])/'native_results.json')['accounts'] if a['complete']]:
        for file in(Path(run)/'artifacts').glob('ohlcv_*.csv'):immutable[sha(file)]=file
    def call(tool,**kw):
        r=json.loads(tool.execute(**kw));receipts.append(dict(tool=tool.name,arguments=kw,result=r));save(out/'tool_receipts.json',receipts);assert r['status']=='ok',r;return r
    for policy,definition in p['policies'].items():
        for cost in p['costs']:
            assert shutil.disk_usage(HERE).free>1024**3
            key=policy+'_'+cost;prior=Path(p['baseline_runs'][cost]);base=read(prior/'config.json');row=dict(key=key,policy=policy,cost=cost,complete=False,actual_initial_bench_rows=0);artifact=None
            print('START_NATIVE_PAIRWISE_ACCOUNT',key,flush=True)
            try:
                h=call(CreateHypothesisTool(),title=HERE.name+'_'+key,universe='equity_us',status='testing',thesis=definition,signal_definition=p['rule'],data_sources=['local'],skills=['strategy-dev-manager','event-driven'],invalidation_notes=p['no_rescue']);hid=h['hypothesis']['hypothesis_id'];row['hypothesis_id']=hid
                generated=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date=base['start_date'],end_date=base['end_date']);run=Path(generated['run_dir']);row['run_dir']=str(run);call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run));signal=run/'code/signal_engine.py'
                code=(prior/'code/signal_engine.py').read_text();field={'control':'score_monthly_baseline','expanded_control':'score_monthly_baseline','ranker':'score_monthly_pairwise'}[policy];code=code.replace("SCORE_FIELD = 'score_monthly_baseline'",f"SCORE_FIELD = '{field}'");ast.parse(code);signal.write_text(code)
                artifact=call(SdmRegisterTool(),artifact_type='strategy',name=HERE.name+'_'+key,hypothesis_id=hid,universe='equity_us',source_url=p['source_url'],signal_engine_path=str(signal),signal_definition=definition,entry_rules='Unchanged original monthly SignalEngine/ranking/Top10drop1 and adaptive budget',exit_rules='Original monthly holdings selector/Top10drop1',position_sizing='Original adaptive whole-share/unlevered/native cash settlement',intended_use='Conditional historical research only',limitations='Frozen pairwise completion;retrospective non-election1:1close delivery;current-provider execution quotes;not broker custody or independentOOS')['artifact'];row['artifact_id']=artifact['id']
                cfg=dict(base,artifact_id=artifact['id'],bench_type='initial')
                if policy!='control':
                    cfg['codes']=list(base['codes'])+['PSKY.US']
                    cfg['us_corporate_actions']=[p['replacement_action'] if e['symbol']=='PARA.US' else e for e in base['us_corporate_actions']]
                if policy=='ranker':
                    old=next(a for a in read(Path(p['prior_study'])/'native_results.json')['accounts'] if a['key']==key)
                    assert signal.read_bytes()==(Path(old['run_dir'])/'code/signal_engine.py').read_bytes()
                save(run/'config.json',cfg)
                shutil.copyfile(p['original_bridge'] if policy=='control' else p['expanded_bridge'],run/'data_bridge.yaml')
                os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
                result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result);row['native_status']=result.get('status');row['native_error']=result.get('error')
                benches=[asdict(b)for b in st.get_bench_history(artifact['id'])];save(run/'bench_readback.json',benches);row['actual_initial_bench_rows']=len(benches)
                if result.get('status')=='ok':
                    assert result['bench_record']['status']=='recorded'and len(benches)==1
                    call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes='Actual native execution-only completion and original503/expanded504 controls;no model change or delivery certification')
                    equity=pd.read_csv(run/'artifacts/equity.csv',float_precision='round_trip');nav=np.r_[10000.,equity.equity.to_numpy()];span=(pd.Timestamp(cfg['end_date'])-pd.Timestamp(cfg['evaluation_start_date'])).days
                    cagr=float((nav[-1]/10000.)**(365.25/span)-1);dd=float((nav/np.maximum.accumulate(nav)-1).min())
                    row.update(complete=True,calendar_cagr=cagr,max_drawdown=dd,meets_50_25=bool(cagr>=.5 and dd>=-.25))
                else:assert not benches;row.update(calendar_cagr=None,max_drawdown=None,full_window_result='UNKNOWN')
                for file in(run/'artifacts').glob('ohlcv_*.csv'):
                    digest=sha(file);old=immutable.get(digest)
                    if old is not None:
                        assert file.read_bytes()==old.read_bytes();temporary=file.with_suffix('.dedup');os.link(old,temporary);os.replace(temporary,file);links.append(dict(path=str(file),source=str(old),sha256=digest))
                    else:immutable[digest]=file
            except Exception as error:
                row.update(error=repr(error),full_window_result='UNKNOWN_native_or_validation_failure')
            finally:
                if artifact is not None:call(SdmStatusTool(),action='disable',artifact_id=artifact['id'],reason='Frozen research only;retain failures/UNKNOWN;no deployment')
                results.append(row);save(HERE/'native_progress.json',results);save(HERE/'storage_links.json',links)
                print('DONE_NATIVE_PAIRWISE_ACCOUNT',key,row.get('native_status'),row.get('calendar_cagr'),row.get('max_drawdown'),flush=True)
            if policy=='control':
                assert row['complete'],'Unchanged control must complete before stop accounts'
                expected=p['original_financial_hashes'][cost]
                for name,h in expected.items():assert sha(Path(row['run_dir'])/name)==h,(key,name,'control differs')
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True)as db:
        n=db.execute('SELECT count(*)FROM bench_history').fetchone()[0];disabled=db.execute("SELECT count(*)FROM artifacts WHERE status='disabled'").fetchone()[0]
    assert len(results)==6 and disabled==6 and n==sum(r['actual_initial_bench_rows']for r in results)
    for group in ['owner_hashes','input_hashes']:
        for name,h in frozen[group].items():assert sha(name)==h,name
    save(HERE/'native_results.json',dict(status='all6actualattempts_terminal',attempts=6,actual_completed_accounts=sum(r['complete']for r in results),actual_initial_benches=n,disabled_research_artifacts=disabled,accounts=results,new_factor_analysis_calls=0,new_Registry_definitions=0,independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    print('NATIVE_PAIRWISE_COHORT_TERMINAL',n,'actualbenches',flush=True)
if __name__=='__main__':main()
