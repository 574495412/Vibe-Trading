"""Independent target arithmetic on native funded state;never simulates trades."""
from pathlib import Path
from collections import defaultdict
import json

import numpy as np
import pandas as pd


def expected_panel(row,prepared,protocol,data,targets,artifacts):
    if row['policy']=='baseline':
        from baseline_target_audit import expected_panel as baseline
        return baseline(row,prepared,protocol,data,targets,artifacts)
    decisions=dict(zip(prepared['calendars']['monthly']['executions'],prepared['calendars']['monthly']['decisions'],strict=True))
    trace=json.loads((artifacts/'selector_state_trace.json').read_text())
    assert len(trace)==len(decisions)==42
    journal={x['date']:x for x in json.loads((artifacts/'cash_account_journal.json').read_text())}
    fills=defaultdict(list)
    for line in (artifacts/'fills.jsonl').read_text().splitlines():
        f=json.loads(line);fills[f['timestamp'][:10]].append(f)
    schedule=json.loads(Path(prepared['source_schedule_path']).read_text())
    expected=pd.DataFrame(np.nan,index=targets.index,columns=targets.columns)
    records=[]
    for item in trace:
        day=item['timestamp'][:10];decision=decisions[day]
        assert schedule[day][0]==decision and decision<day
        state=item['state'];equity=state['equity'];positions=state['positions']
        for symbol,value in state['opens'].items():
            actual=float(data[symbol].loc[pd.Timestamp(day),'open'])
            assert (value is None and not np.isfinite(actual)) or value==actual
        bought=sum(f['notional']+f['fee'] for f in fills[day] if f['signed_quantity']>0)
        assert abs(state['available_cash']-(journal[day]['available_cash']+bought))<1e-5
        cash_before=journal[day]['capital_including_claims']
        for f in fills[day]:
            cash_before+=f['signed_quantity']*f['execution_price']+f['fee']
        open_value=sum(p['size']*state['opens'][s] for s,p in positions.items())
        assert abs(cash_before+open_value-equity)<1e-5
        values={}
        for symbol,frame in data.items():
            at=pd.Timestamp(decision)
            if at in frame.index and frame.at[at,'decision_systematic']==1:
                value=frame.at[at,'score_monthly_systematic']
                if pd.notna(value):values[symbol]=float(value)
        keep={s:p['size']*state['opens'][s]/equity for s,p in positions.items()}
        additions=[]
        if len(values)>=100:
            # Independent numpy scalar quantiles,not the native pandas planner.
            ordered_values=sorted(values.values())
            def quantile(q):
                at=(len(ordered_values)-1)*q;a=int(np.floor(at));b=int(np.ceil(at))
                return ordered_values[a]+(at-a)*(ordered_values[b]-ordered_values[a])
            low,high=quantile(.75),quantile(.9)
            keep={s:w for s,w in keep.items() if s in values and values[s]>=low}
            slots=max(0,10-len(keep))
            budget=max(0.,state['available_cash'])/slots if slots else 0.
            if schedule[day][1] is True and slots and budget>=50:
                for symbol in sorted(values,key=lambda s:(-values[s],s)):
                    if symbol in keep or values[symbol]<high:continue
                    price=state['opens'].get(symbol)
                    if price is None or price<=0:continue
                    keep[symbol]=budget/equity;additions.append(symbol)
                    if len(keep)>=10:break
        assert set(keep)==set(item['selected'])
        assert all(abs(keep[s]-item['selected'][s])<1e-12 for s in keep)
        expected.loc[pd.Timestamp(day)]=0.
        expected.loc[pd.Timestamp(day),list(keep)]=list(keep.values())
        exits=set(positions)-set(keep)
        records.append(dict(decision=decision,execution=day,selected=sorted(keep),
                            held_before=sorted(positions),additions=additions,
                            regime_ok=schedule[day][1],elective_replacements=len(exits),
                            available_cash_verified=True,open_equity_verified=True))
    return expected.ffill().fillna(0.),records
