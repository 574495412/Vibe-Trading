"""Auxiliary native-runner replay:inspect an exception traceback,never returns."""
from pathlib import Path
from dataclasses import asdict
from datetime import datetime,timezone
import json,os,shutil,hashlib

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False,default=str)+'\n')

def main():
    out=HERE/'runtime';debug=out/'native_exception_replay';debug.mkdir(exist_ok=False);(debug/'code').mkdir()
    source=next(r for r in read(out/'accounts.json')if r['key']=='source_standard');prior=Path(source['run_dir'])
    config=read(prior/'config.json');config.pop('artifact_id');config.pop('bench_type');save(debug/'config.json',config)
    shutil.copyfile(prior/'code/signal_engine.py',debug/'code/signal_engine.py');shutil.copyfile(prior/'data_bridge.yaml',debug/'data_bridge.yaml')
    assert sha(prior/'code/signal_engine.py')==sha(debug/'code/signal_engine.py')
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_LOCAL_DATA_CONFIG=str(debug/'data_bridge.yaml'),VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(out/'matplotlib'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    frozen=read(HERE/'execution_freeze_v2.json')
    for p,h in frozen['owner_hashes'].items():assert sha(p)==h,p
    save(HERE/'native_debug_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),debug_script_sha256=sha(__file__),original_failed_run=str(prior),debug_config_sha256=sha(debug/'config.json'),signal_sha256=sha(debug/'code/signal_engine.py'),bridge_sha256=sha(debug/'data_bridge.yaml'),before_replay=True,financial_contract_unchanged=True,only_config_changes='Remove artifact_id and bench_type;auxiliary diagnosis not registered economics'))
    from backtest.runner import main as native_main
    try:native_main(debug)
    except Exception as exc:
        tb=exc.__traceback__;found=None
        while tb is not None:
            frame=tb.tb_frame
            if frame.f_code.co_name=='execute'and frame.f_code.co_filename.endswith('/cash_unit_orders.py'):found=frame
            tb=tb.tb_next
        assert found is not None
        locals=found.f_locals;units=locals['self'];engine=units.engine;timestamp=locals['timestamp']
        context=dict(timestamp=timestamp.isoformat(),exception=type(exc).__name__+':'+str(exc),active_symbol=locals.get('symbol'),books=units.books,positions={s:asdict(p)for s,p in engine.positions.items()},current_actions=[r for r in engine._cash_events if r['date']==str(timestamp.date())],actual_native_prefix_fills=len(engine.fill_records),actual_fills=[asdict(f)for f in engine.fill_records])
        save(debug/'failure_context.json',context)
        save(HERE/'native_debug_result.json',dict(status='verified_native_exception_context',debug_run=str(debug),original_run=str(prior),failure_timestamp=context['timestamp'],exception=context['exception'],active_symbol=context['active_symbol'],current_actions=context['current_actions'],actual_native_prefix_fills=context['actual_native_prefix_fills'],new_official_accounts=0,new_benches=0,complete_window_return_evidence=False,account_CAGR=None,account_max_drawdown=None,goal_complete=False))
        for p,h in frozen['owner_hashes'].items():assert sha(p)==h,p
        print(json.dumps(read(HERE/'native_debug_result.json')),flush=True)
    else:raise AssertionError('Expected original native failure was not reproduced')

if __name__=='__main__':main()
