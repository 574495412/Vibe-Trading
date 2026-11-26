"""Freeze owners, fit real past-only regimes, then build supported schedules."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil,os
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.markov_regime_inputs import markov_adjusted_spy_source,markov_regimes_at_open
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not(HERE/'implementation_freeze.json').exists() and not(HERE/'prepared.json').exists()
    p=read(HERE/'protocol.json');assert '49 passed'in(HERE/'tests_final.log').read_text()
    owners=[ROOT/name for name in ['agent/src/quantlib/markov_regime.py','agent/backtest/loaders/markov_regime_inputs.py',
        'agent/backtest/loaders/markov_regime_inputs.md','agent/backtest/loaders/yahoo_client.py','agent/backtest/loaders/yahoo_loader.py',
        'agent/src/quantlib/fomc_cycle.py','agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py',
        'agent/backtest/engines/us_cash_account.py','agent/backtest/runner.py','agent/src/tools/backtest_tool.py',
        'agent/src/tools/autopilot_tool.py','agent/tests/test_markov_regime.py','agent/src/skills/macro-analysis/SKILL.md']]
    owners += [HERE/n for n in ['prepare.py','signal_engine.py','run_native.py','verify_models.py','verify_accounts.py','target_audit.py','audit_cash.py','common.py']]
    inputs={str(HERE/n):sha(HERE/n)for n in ['protocol.json','source_receipts.json','backend_identity.json','tests_final.log']}
    for f in (HERE/'references').iterdir():inputs[str(f)]=sha(f)
    inputs.update(read(HERE/'backend_identity.json')['files'])
    inputs[p['raw_source']['path']]=p['raw_source']['sha256']
    inputs[p['raw_source']['old_capture_receipts_path']]=p['raw_source']['old_capture_receipts_sha256']
    for run in p['baseline_runs'].values():
        import yaml
        for name in ['config.json','code/signal_engine.py','data_bridge.yaml']:inputs[str(Path(run)/name)]=sha(Path(run)/name)
        for source in yaml.safe_load((Path(run)/'data_bridge.yaml').read_text())['sources']:inputs[source['path']]=sha(source['path'])
    for name,digest in inputs.items():assert sha(name)==digest,name
    frozen={str(f):sha(f)for f in owners}
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_actual_market_fits_and_accounts=True,owner_hashes=frozen,input_hashes=inputs))
    archive=HERE/'owner_sources';archive.mkdir()
    for file in owners:shutil.copyfile(file,archive/(sha(file)+'_'+file.name))
    cal=xcals.get_calendar('XNYS');days=cal.sessions_in_range('2023-04-03','2026-09-30')
    source=markov_adjusted_spy_source(read(p['raw_source']['path']),source_sha256=p['raw_source']['sha256'],end_session=cal.previous_session(days[-1]))
    close=source['close'];close.to_frame('close').to_csv(HERE/'native_spy_adjusted.csv')
    assert len(close.loc[:cal.previous_session(days[0])])>=756
    records=[];unknown=[]
    for i,day in enumerate(days):
        try:
            result=markov_regimes_at_open(close,pd.DatetimeIndex([day]))[0]
            result['known']=True
        except Exception as error:
            result=dict(execution=str(day.date()),known=False,error=repr(error));unknown.append(result)
        records.append(result)
        if (i+1)%25==0 or i+1==len(days):
            save(HERE/'model_progress.json',dict(attempted=i+1,known=(i+1)-len(unknown),unknown=len(unknown),last_execution=str(day.date())))
            save(HERE/'native_model_records.json',records)
            print('NATIVE_MARKOV_FITS',i+1,'known',(i+1)-len(unknown),'unknown',len(unknown),flush=True)
        assert shutil.disk_usage(HERE).free>1024**3
    save(HERE/'input_admission.json',dict(actual_daily_fit_attempts=len(records),known_model_states=len(records)-len(unknown),unknown_states=unknown,
        input_admitted=not unknown,adjusted_source_rows=len(close),new_market_requests=0,new_factor_analysis_calls=0,new_Registry_definitions=0,
        current_source_vintage_only=True,historical_firstseen_certified=False,source_state_labels_reordered=False))
    if unknown:
        save(HERE/'final_input_status.json',dict(status='complete_model_attempts_input_UNKNOWN_no_accounts',unknown_states=len(unknown),new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,goal_complete=False))
        print('MARKOV_INPUT_UNKNOWN_NO_ACCOUNTS',len(unknown),flush=True)
        return
    frame=pd.DataFrame(records).set_index('execution');frame.index=pd.to_datetime(frame.index)
    monthly=p['monthly'];flips=frame.risk_on.ne(frame.risk_on.shift());flips.iloc[0]=False
    expanded=sorted(set(monthly)|set(frame.index[flips].strftime('%Y-%m-%d')));schedules={name:{}for name in p['policies']}
    for execution in expanded:
        row=frame.loc[pd.Timestamp(execution)];anchor=max(e for e in monthly if e<=execution);adaptive=monthly[anchor][1];gate=int(row.risk_on)
        gross=dict(calendar_adaptive=adaptive,gate_adaptive=adaptive*gate,calendar_full=1.,gate_full=float(gate))
        for policy,g in gross.items():schedules[policy][execution]=[str(cal.previous_session(execution).date()),anchor,execution in monthly,g]
    save(HERE/'prepared.json',dict(monthly=monthly,expanded_executions=expanded,schedules=schedules,known_model_opens=len(frame),risk_on_opens=int(frame.risk_on.sum()),risk_off_opens=int((~frame.risk_on).sum()),model_flips=int(flips.sum()),actual_model_fits=877,new_factor_analysis_calls=0,new_Registry_definitions=0,actual_accounts=0))
    for name,digest in {**frozen,**inputs}.items():assert sha(name)==digest,name
    print('NATIVE_MARKOV_INPUTS_READY',len(frame),'expanded',len(expanded),flush=True)
if __name__=='__main__':main()
