"""Independent target reconstruction from actual fills/actions/source scores."""
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
import json,math
import pandas as pd

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())

def expected_panel(row,prepared,protocol,data,targets,artifacts):
    calendar=prepared['calendars']['monthly'];decisions=dict(zip(calendar['executions'],calendar['decisions'],strict=True))
    study=read(HERE/'protocol.json');monthly=study['monthly'];states={r['decision']:r for r in read(HERE/'native_cycle_states.json')}
    fills=defaultdict(list);actions=defaultdict(list)
    for line in(artifacts/'fills.jsonl').read_text().splitlines():
        f=json.loads(line);fills[f['timestamp'][:10]].append(f)
    for a in read(artifacts/'corporate_action_journal.json'):actions[a['processed_session']].append(a)
    held=defaultdict(float);records=[];expected=pd.DataFrame(float('nan'),index=targets.index,columns=targets.columns)
    traces={r['timestamp'][:10]:r for r in read(artifacts/'selector_state_trace.json')}
    for date in targets.index:
        day=str(date.date())
        for a in actions[day]:
            symbol,qty=a['symbol'],held[a['symbol']];assert abs(qty-a['held_size'])<1e-7
            if a['kind']=='split':held[symbol]=qty*a['ratio']-a.get('fractional_size',0)
            elif a['kind']=='merger':held[symbol]=0
            if a.get('child'):
                if a.get('us_stock_merger_cil_contract'):
                    fraction=Fraction(int(qty)*a['stock_ratio_numerator'],a['stock_ratio_denominator']);held[a['child']]+=fraction.numerator//fraction.denominator
                else:held[a['child']]+=qty*a['ratio']
        for f in fills[day]:
            if f['reason']=='modeled_delivered_share_sale':held[f['symbol']]+=f['signed_quantity']
        if day in decisions:
            decision=decisions[day];anchor=max(e for e in monthly if e<=day);source_day,budget=monthly[anchor]
            actual={s:q for s,q in held.items()if q>1e-8};trace=traces[day]
            assert set(trace['state']['positions'])==set(actual)
            for s,q in actual.items():
                assert abs(trace['state']['positions'][s]['size']-q)<1e-7
                assert abs(trace['state']['opens'][s]-float(data[s].loc[date,'open']))<1e-7
            phase=states[decision];gross=budget
            if row['policy']=='mean_budget':gross=.75*budget
            elif row['policy']in ['cycle_only','cycle_blend']and phase['known']:
                gross=budget*((.5+.5*int(phase['even']))if row['policy']=='cycle_blend'else int(phase['even']))
            ordered=sorted((s for s in data if pd.Timestamp(source_day)in data[s].index and pd.notna(data[s].loc[source_day,'score_monthly_baseline'])),key=lambda s:(-float(data[s].loc[source_day,'score_monthly_baseline']),s))
            weights={};swaps=0
            if gross and day not in monthly and actual:
                amounts={s:q*float(data[s].loc[date,'open'])for s,q in actual.items()};total=math.fsum(amounts.values())
                weights={s:gross*v/total for s,v in amounts.items()}
            elif gross and len(ordered)>=10:
                incumbents=[s for s in ordered if s in actual][:10]
                selected=set(incumbents)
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
            assert set(trace['selected'])==set(weights)
            assert all(abs(trace['selected'][s]-v)<1e-10 for s,v in weights.items())
            records.append(dict(decision=decision,execution=day,latest_monthly_decision=source_day,held_before=actual,selected=sorted(weights),gross=gross,monthly=day in monthly,elective_replacements=swaps,funded_state_exact=True))
        for f in fills[day]:
            if f['reason']!='modeled_delivered_share_sale':held[f['symbol']]+=f['signed_quantity']
    assert len(records)==len(decisions)
    return expected.ffill().fillna(0.),records
