"""Use official study APIs in a separate store, no bench or trading approval."""
import argparse,json,os,sys,hashlib,traceback
from pathlib import Path
from datetime import datetime,timezone

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]


def main(out):
    out=out.resolve();out.mkdir(parents=True,exist_ok=False);runtime=out/'runtime'
    summary=json.loads((HERE/'results_summary.json').read_text())
    assert summary['decision']['status']=='REJECTED_NO_REPEATABLE_FACTOR_FUNDING_INCREMENT'
    os.environ.update(VIBE_TRADING_HOME=str(runtime),VIBE_TRADING_HYPOTHESES_PATH=str(runtime/'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(runtime/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(out),VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(runtime/'matplotlib'),XDG_CACHE_HOME=str(runtime/'cache'))
    sys.dont_write_bytecode=True;sys.path.insert(0,str(ROOT/'agent'));os.chdir(out)
    blocked=[]
    def guard(event,args):
        if event.startswith('socket.') and event!='socket.__new__':
            known=event=='socket.bind' and args[1]==('::1',0) and any(f.filename.endswith('/urllib3/util/connection.py') and f.name=='_has_ipv6' for f in traceback.extract_stack(limit=12))
            blocked.append({'event':event,'known_dependency_probe':known});raise RuntimeError('offline registration')
        if event in ['subprocess.Popen','os.system','os.posix_spawn','os.spawn']:raise RuntimeError('No subprocess')
        targets=[]
        if event=='open':
            path,mode,flags=args
            if any(c in (mode or '') for c in 'wax+') or flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC):targets=[path]
        elif event in ['os.mkdir','os.remove','os.rmdir','os.chmod','os.truncate','sqlite3.connect']:targets=[args[0]]
        elif event=='os.rename':targets=list(args[:2])
        for path in targets:
            if isinstance(path,(str,bytes,os.PathLike)) and not Path(os.fsdecode(path)).resolve().is_relative_to(out):raise RuntimeError('Write outside isolated store')
    sys.addaudithook(guard)
    from src.tools.hypothesis_tool import CreateHypothesisTool,LinkBacktestTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.hypotheses import HypothesisRegistry,default_hypotheses_path
    from src.strategy_store._shared import get_store
    from src.config.paths import get_runtime_root
    store=get_store();assert store.db_path.resolve()==runtime/'strategy_store.db' and default_hypotheses_path().resolve()==runtime/'hypotheses.json' and get_runtime_root().resolve()==runtime
    evidence=out/'evidence';evidence.mkdir()
    for filename in ['results_summary.json','protocol.json','verification_summary.json']:(evidence/filename).write_bytes((HERE/filename).read_bytes())
    receipts=[]
    def call(tool,**kw):
        result=json.loads(tool.execute(**kw));assert result.get('status')=='ok',result
        receipts.append({'tool':tool.name,'result':result});return result
    records=[]
    for name in ['tracking_rounding']:
        rows=[a for a in summary['accounts'] if a['mode']==name]
        signal='Frozen EQ/EQ_M12/M12 and ETF weights;one-pass positive squared-dollar-error reducing integer target rounding,descending gain then symbol;at most one extra share within original gross budget'
        notes='Rejected: no factor application improves its own baseline in all four cost/claim cases;all factor applications remain below SPY. Actual cash utilization can fall despite smaller target rounding gaps under proportional settled-cash integer buys. Full-common control remains incomplete at MRO or PARA. Counterfactual instantaneous funds and zero costs are diagnostics, not candidates. No new factor, native parity or paper admission.'
        h=call(CreateHypothesisTool(),title=f'20261106 {name} funding allocation rejected',thesis='Test whether whole-share target-error reduction improves executable net returns at10000USD',status='rejected',universe='2022 fixed historical US cohort;EQ/M12 common mask',signal_definition=signal,data_sources=['Frozen SEC quarterly inputs and audited price/lifecycle research'],invalidation_notes=notes)['hypothesis']
        a=call(SdmRegisterTool(),artifact_type='strategy',name=f'funding_execution_20261106_v1_{name}',universe='US historical equity common mask',
            signal_definition=signal,entry_rules='Existing frozen monthly targets;next-open integer buys with settled cash',exit_rules='Monthly target removals/reductions and source-grounded corporate actions',
            position_sizing='Frozen theoretical weights;single-share rounding changes registered separately;unchanged gross budget,no leverage',hypothesis_id=h['hypothesis_id'],developer='Vibe-Trading research',model_version='funding_execution_rd_20261106_v1',
            validation_status='rejected',intended_use='Offline failed research evidence only',limitations=notes)['artifact']
        call(LinkBacktestTool(),hypothesis_id=h['hypothesis_id'],backtest_run_dir=str(evidence),metrics={'source_engine':'isolated existing cash screen adaptation','accounts':rows},validation={'economic_screen_pass':False,'paper_admission':False,'official_engine_executed':False,'independent_oos_verified':False},notes=notes)
        records.append({'candidate':name,'hypothesis_id':h['hypothesis_id'],'artifact_id':a['id'],'validation_status':a['validation_status'],'paper_admission':False})
    assert len(HypothesisRegistry().list())==1
    for a in store.list_artifacts():assert a.validation_status.value=='rejected' and a.approver is None and not store.get_bench_history(a.id)
    assert all(x['known_dependency_probe'] for x in blocked)
    (out/'tool_receipts.json').write_text(json.dumps(receipts,indent=2))
    result={'status':'OFFICIAL_RESEARCH_REGISTERED_REJECTED_ISOLATED','at_utc':datetime.now(timezone.utc).isoformat(),'candidates':records,
        'outbound_connections':0,'blocked_dependency_probes':blocked,'web_runtime_modified':False,'bench_records_created':0,'orders_enabled':False,
        'summary_sha256':hashlib.sha256((HERE/'results_summary.json').read_bytes()).hexdigest()}
    (out/'summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);main(parser.parse_args().output)
