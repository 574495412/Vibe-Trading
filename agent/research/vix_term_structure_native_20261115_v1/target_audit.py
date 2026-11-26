"""Independent term/budget targets from actual fills and native source bars."""
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
import json,math
import pandas as pd
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def expected_panel(row,prepared,protocol,data,targets,artifacts):
    study=read(HERE/'protocol.json');monthly=study['monthly'];executions=prepared['calendars']['monthly']['executions']
    raw=[]
    for name in ['VIX','VIX3M']:
        frame=pd.read_csv(HERE/'references'/(name+'_History.csv'));frame.index=pd.to_datetime(frame.DATE,format='%m/%d/%Y');raw.append(frame)
    fills=defaultdict(list);actions=defaultdict(list)
    for line in(artifacts/'fills.jsonl').read_text().splitlines():
        fill=json.loads(line);fills[fill['timestamp'][:10]].append(fill)
    for a in read(artifacts/'corporate_action_journal.json'):actions[a['processed_session']].append(a)
    trace={r['timestamp'][:10]:r for r in read(artifacts/'selector_state_trace.json')}
    held=defaultdict(float);records=[];expected=pd.DataFrame(float('nan'),index=targets.index,columns=targets.columns)
    import exchange_calendars as xcals
    cal=xcals.get_calendar('XNYS')
    for date in targets.index:
        day=str(date.date())
        for a in actions[day]:
            symbol=a['symbol'];qty=held[symbol];assert abs(qty-a['held_size'])<1e-7
            if a['kind']=='split':held[symbol]=qty*a['ratio']-a.get('fractional_size',0)
            elif a['kind']=='merger':held[symbol]=0
            if a.get('child'):
                if a.get('us_stock_merger_cil_contract'):
                    fraction=Fraction(int(qty)*a['stock_ratio_numerator'],a['stock_ratio_denominator']);held[a['child']]+=fraction.numerator//fraction.denominator
                else:held[a['child']]+=qty*a['ratio']
        for fill in fills[day]:
            if fill['reason']=='modeled_delivered_share_sale':held[fill['symbol']]+=fill['signed_quantity']
        if day in executions:
            prior=cal.previous_session(date);anchor=max(e for e in monthly if e<=day);source_day,adaptive=monthly[anchor]
            gate=float(raw[1].loc[prior,'CLOSE'])/float(raw[0].loc[prior,'CLOSE'])>1.
            assert row['policy']in ['calendar_adaptive','gate_adaptive','calendar_full','gate_full']
            gross=adaptive if row['policy'].endswith('adaptive')else 1.
            if row['policy'].startswith('gate_'):gross*=int(gate)
            actual={s:q for s,q in held.items()if q>1e-8};observed=trace[day]
            assert set(actual)==set(observed['state']['positions'])
            for s,q in actual.items():
                assert abs(observed['state']['positions'][s]['size']-q)<1e-7
                assert abs(observed['state']['opens'][s]-float(data[s].loc[date,'open']))<1e-7
            ordered=sorted((s for s in data if pd.Timestamp(source_day)in data[s].index and pd.notna(data[s].loc[source_day,'score_monthly_baseline'])),key=lambda s:(-float(data[s].loc[source_day,'score_monthly_baseline']),s))
            weights={};swaps=0
            if gross and day not in monthly and actual:
                amounts={s:q*float(data[s].loc[date,'open'])for s,q in actual.items()};total=math.fsum(amounts.values());weights={s:gross*v/total for s,v in amounts.items()}
            elif gross and len(ordered)>=10:
                incumbents=[s for s in ordered if s in actual][:10];selected=set(incumbents)
                for s in ordered:
                    if len(selected)>=10:break
                    selected.add(s)
                ranks={s:i for i,s in enumerate(ordered)}
                for entrant in ordered:
                    if entrant in selected:continue
                    worst=max(selected,key=ranks.__getitem__)
                    if ranks[entrant]>=ranks[worst]or len(set(incumbents)-selected)>=1:break
                    selected.remove(worst);selected.add(entrant)
                swaps=len(set(incumbents)-selected);weights=dict.fromkeys(selected,gross/10)
            expected.loc[date]=0.
            if weights:expected.loc[date,list(weights)]=list(weights.values())
            assert set(observed['selected'])==set(weights)
            assert all(abs(observed['selected'][s]-v)<1e-10 for s,v in weights.items())
            records.append(dict(execution=day,source_session=str(prior.date()),latest_monthly_decision=source_day,term_gate=gate,monthly=day in monthly,gross=gross,held_before=actual,selected=sorted(weights),elective_replacements=swaps,funded_state_exact=True))
        for fill in fills[day]:
            if fill['reason']!='modeled_delivered_share_sale':held[fill['symbol']]+=fill['signed_quantity']
    assert len(records)==len(executions)
    return expected.ffill().fillna(0.),records
