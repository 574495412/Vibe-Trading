"""Native term states and supported selector schedules;no cash/NAV simulator."""
from pathlib import Path
from datetime import datetime,timezone
import ast,hashlib,json
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.cboe_term_structure import vix_term_structure_at_open
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sources():
    result=[]
    for name in ['VIX','VIX3M']:
        path=HERE/'references'/(name+'_History.csv');receipt=next(r for r in read(HERE/'source_receipts.json')if r['path']==str(path))
        assert sha(path)==receipt['sha256']
        result.append(dict(index_id=name,body=path.read_bytes(),source_url=receipt['url'],source_sha256=receipt['sha256']))
    return result
def main():
    assert not(HERE/'prepared.json').exists()
    assert '53 passed'in(HERE/'tests.log').read_text()
    p=read(HERE/'protocol.json')
    for name,h in p['input_hashes'].items():assert sha(name)==h,name
    # Independently recover the original budget literal,not an inferred path.
    source=Path(p['baseline_runs']['standard'])/'code/signal_engine.py';nodes=ast.parse(source.read_text()).body
    budget=next(ast.literal_eval(n.value)for n in nodes if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='EXPOSURE_BY_EXECUTION'for t in n.targets))
    assert {k:list(v)for k,v in budget.items()}==p['monthly']
    owners=[ROOT/name for name in ['agent/backtest/loaders/cboe_term_structure.py','agent/backtest/loaders/cboe_vix.py','agent/src/quantlib/fomc_cycle.py','agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/engines/us_cash_account.py','agent/backtest/runner.py','agent/src/tools/backtest_tool.py','agent/src/tools/autopilot_tool.py','agent/src/skills/strategy-dev-manager/SKILL.md','agent/tests/test_cboe_term_structure.py']]
    owners += [HERE/'prepare.py',HERE/'tests.log',HERE/'protocol.json',HERE/'signal_engine.py',HERE/'run_native.py']
    frozen={str(x):sha(x)for x in owners}
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_actual_term_states_and_accounts=True,owner_hashes=frozen,input_hashes=p['input_hashes']))
    cal=xcals.get_calendar('XNYS');dates=cal.sessions_in_range('2023-04-03','2026-09-30');a,b=sources()
    native=vix_term_structure_at_open(a,b,dates);frame=native['data'];frame.to_csv(HERE/'native_term_states.csv')
    unknown=frame.loc[~frame.known]
    save(HERE/'input_admission.json',dict(selected_opens=len(frame),known_opens=int(frame.known.sum()),unknown_opens=len(unknown),source_audits=native['source_audits'],historical_first_seen_certified=False,modeled_clock_only=True,actual_accounts=0))
    if len(unknown):raise ValueError('Incomplete source term observations;no account dispatch')
    # Independently parse raw source closes and verify every used session.
    raw=[]
    for source in [a,b]:
        import io
        r=pd.read_csv(io.BytesIO(source['body']));r.index=pd.to_datetime(r.DATE,format='%m/%d/%Y');raw.append(r)
    for day,row in frame.iterrows():
        prior=cal.previous_session(day);assert row.source_session==prior
        ratio=float(raw[1].loc[prior,'CLOSE'])/float(raw[0].loc[prior,'CLOSE'])
        assert ratio==row.ratio and bool(row.risk_on)==(ratio>1.)and row.available_at<=cal.session_open(day)
    # Source future mutations and prefix truncation are read through the native
    # loader before accounts. Source-byte hashes differ;primary state cells do not.
    cut=pd.Timestamp('2024-12-16');changed=dict(b);r=raw[1].copy();r.loc[r.index>=cut,['OPEN','HIGH','LOW','CLOSE']]*=100
    body=r.reset_index(drop=True).to_csv(index=False).encode();changed.update(body=body,source_sha256=hashlib.sha256(body).hexdigest())
    later=vix_term_structure_at_open(a,changed,dates[dates<=cut])['data']
    pd.testing.assert_frame_equal(frame.loc[:cut],later,check_exact=True)
    truncated=[]
    for source,r in zip([a,b],raw):
        body=r.loc[r.index<cut].reset_index(drop=True).to_csv(index=False).encode();truncated.append(dict(source,body=body,source_sha256=hashlib.sha256(body).hexdigest()))
    prefix=vix_term_structure_at_open(*truncated,dates[dates<=cut])['data'];pd.testing.assert_frame_equal(frame.loc[:cut],prefix,check_exact=True)
    monthly=p['monthly'];flips=frame.risk_on.ne(frame.risk_on.shift()).fillna(False);flips.iloc[0]=False
    expanded=sorted(set(monthly)|set(frame.index[flips].strftime('%Y-%m-%d')));schedules={name:{}for name in p['policies']}
    for execution in expanded:
        row=frame.loc[pd.Timestamp(execution)];anchor=max(e for e in monthly if e<=execution);adaptive=monthly[anchor][1];gate=int(row.risk_on)
        gross=dict(calendar_adaptive=adaptive,gate_adaptive=adaptive*gate,calendar_full=1.,gate_full=float(gate))
        for policy,g in gross.items():schedules[policy][execution]=[str(cal.previous_session(execution).date()),anchor,execution in monthly,g]
    save(HERE/'prepared.json',dict(monthly=monthly,expanded_executions=expanded,schedules=schedules,known_term_opens=len(frame),risk_on_opens=int(frame.risk_on.sum()),risk_off_opens=int((~frame.risk_on).sum()),term_flips=int(flips.sum()),scalar_ratio_checks=len(frame),actual_future_and_prefix_state_cells=2*frame.loc[:cut].size,new_factor_analysis_calls=0,new_Registry_definitions=0,actual_accounts=0))
    for name,h in frozen.items():assert sha(name)==h,name
    print('NATIVE_TERM_INPUTS_READY',len(frame),'expanded',len(expanded),'flips',int(flips.sum()),flush=True)
if __name__=='__main__':main()
