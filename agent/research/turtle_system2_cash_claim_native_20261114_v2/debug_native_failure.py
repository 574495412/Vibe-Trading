"""Auxiliary native traceback replay;not a registered economic account."""
from pathlib import Path
from datetime import datetime,timezone
from dataclasses import asdict
import json,os,shutil,hashlib,math

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False,default=str)+'\n')

def effective_owners():
    owners=read(HERE/'implementation_freeze.json')['owner_hashes']
    for p,change in read(HERE/'validation_amendment.json')['owner_override'].items():
        assert owners[p]==change['old_sha256'];owners[p]=change['new_sha256']
    return owners

def main():
    out=HERE/'runtime';debug=out/'native_exception_replay';debug.mkdir(exist_ok=False);(debug/'code').mkdir()
    source=next(r for r in read(out/'accounts.json')if r['key']=='source_standard');assert source['status']=='error';prior=Path(source['run_dir'])
    cfg=read(prior/'config.json');cfg.pop('artifact_id');cfg.pop('bench_type');save(debug/'config.json',cfg)
    for name in ['code/signal_engine.py','data_bridge.yaml']:shutil.copyfile(prior/name,debug/name)
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE.parent),VIBE_TRADING_LOCAL_DATA_CONFIG=str(debug/'data_bridge.yaml'),VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(out/'matplotlib'))
    from src.config.accessor import reset_env_config
    reset_env_config();owners=effective_owners()
    for p,h in owners.items():assert sha(p)==h,p
    save(HERE/'debug_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),script_sha256=sha(__file__),source_run=str(prior),config_sha256=sha(debug/'config.json'),signal_sha256=sha(debug/'code/signal_engine.py'),native_owners=owners,financial_rules_unchanged=True,before_auxiliary_replay=True))
    from backtest.runner import main as native_main
    try:native_main(debug)
    except Exception as exc:
        tb=exc.__traceback__;unit_frame=policy_frame=None
        while tb:
            frame=tb.tb_frame
            if frame.f_code.co_filename.endswith('/cash_unit_orders.py')and frame.f_code.co_name in ('execute','observe'):unit_frame=frame
            if frame.f_code.co_filename.endswith('/turtle_system2.py')and frame.f_code.co_name=='plan':policy_frame=frame
            tb=tb.tb_next
        assert unit_frame is not None
        units=unit_frame.f_locals['self'];engine=units.engine;timestamp=unit_frame.f_locals['timestamp']
        symbol=policy_frame.f_locals.get('symbol')if policy_frame else unit_frame.f_locals.get('symbol');bar=policy_frame.f_locals.get('b')if policy_frame else None
        selected={k:(float(v)if math.isfinite(float(v))else None)for k,v in(bar or {}).items()if k in ['open','high','low','close']or k.startswith('turtle_')}
        context=dict(timestamp=timestamp.isoformat(),exception=type(exc).__name__+':'+str(exc),active_symbol=symbol,selected_bar=selected,books=units.books,positions={s:asdict(p)for s,p in engine.positions.items()},known_cash_claims=engine._known_cash_merger_claims,cash_receivables=engine._cash_receivables,retirements=[r for r in engine._day_journal if r['event']=='unit_known_cash_merger_retirement'],actual_native_prefix_fills=len(engine.fill_records),actual_fills=[asdict(f)for f in engine.fill_records])
        save(debug/'failure_context.json',context)
        save(HERE/'debug_result.json',dict(status='verified_native_failure_context',debug_run=str(debug),original_run=str(prior),timestamp=context['timestamp'],exception=context['exception'],active_symbol=symbol,selected_bar=selected,actual_native_prefix_fills=context['actual_native_prefix_fills'],retired_cash_unit_symbols=[r['symbol']for r in context['retirements']],new_official_accounts=0,new_benches=0,full_window_return_evidence=False,account_CAGR=None,account_max_drawdown=None,goal_complete=False))
        for p,h in owners.items():assert sha(p)==h,p
        print(json.dumps(read(HERE/'debug_result.json')),flush=True)
    else:raise AssertionError('Expected actual failure not reproduced')

if __name__=='__main__':main()
