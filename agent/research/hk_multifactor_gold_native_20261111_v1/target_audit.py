"""Independent stock-dropout selection and sleeve targets from actual fills."""
from collections import defaultdict
import json
import pandas as pd
from common import read


def expected_panel(row,prepared,protocol,data,targets,artifacts):
    rules=protocol['markets']['HK'];cal=prepared['calendars']['monthly'];clock=dict(zip(cal['executions'],cal['decisions'],strict=True))
    plan=read(prepared['portfolio_plan']);table=pd.read_csv(prepared['scores'][row['policy']]['path'],index_col=0,float_precision='round_trip')
    fills=defaultdict(list);actions=defaultdict(list)
    for line in (artifacts/'fills.jsonl').read_text().splitlines():
        f=json.loads(line);fills[f['timestamp'][:10]].append(f)
    for a in read(artifacts/'corporate_action_journal.json'):actions[a['processed_session']].append(a)
    held=defaultdict(float);expected=pd.DataFrame(float('nan'),index=targets.index,columns=targets.columns);records=[]
    for date in targets.index:
        day=date.date().isoformat()
        for a in actions[day]:
            assert abs(held[a['symbol']]-a['held_size'])<1e-7
            if a['kind']=='split':held[a['symbol']]=held[a['symbol']]*a['ratio']-a.get('fractional_size',0)
            elif a['kind']=='merger':held[a['symbol']]=0
            if a.get('child'):held[a['child']]+=a['held_size']*a['ratio']
        for f in fills[day]:
            if f['reason']=='modeled_delivered_share_sale':held[f['symbol']]+=f['signed_quantity']
        if day in clock:
            decision=clock[day];expected.loc[date]=0.;selected=set();swaps=0
            actual={s for s,v in held.items() if v>1e-8};policy=row['policy'];budget=rules['budget'];k=rules['top_k']
            if day not in plan['exit_executions']:
                if policy=='benchmark':expected.at[date,'2800.HK']=1.
                elif policy in ['gold','gold_trend']:
                    if policy=='gold' or plan['gold_gate_by_execution'][day]:expected.at[date,'2840.HK']=budget
                else:
                    values=table.loc[decision].dropna();ordered=sorted(values.index,key=lambda s:(-values[s],s))
                    rank={s:i for i,s in enumerate(ordered)};incumbents=sorted(actual&rank.keys(),key=rank.__getitem__)[:k]
                    selected=set(incumbents)
                    if len(ordered)<k:selected.clear()
                    else:
                        for entrant in ordered:
                            if len(selected)>=k:break
                            selected.add(entrant)
                        for entrant in ordered:
                            if entrant in selected:continue
                            worst=max(selected,key=rank.__getitem__)
                            if rank[entrant]>=rank[worst] or len(set(incumbents)-selected)>=1:break
                            selected.remove(worst);selected.add(entrant)
                    swaps=len(set(incumbents)-selected);stockbudget=budget if policy=='stock' else budget/2
                    if selected:expected.loc[date,sorted(selected)]=stockbudget/k
                    if policy=='mix' or policy=='mix_trend' and plan['gold_gate_by_execution'][day]:expected.at[date,'2840.HK']=budget/2
            records.append(dict(decision=decision,execution=day,selected=sorted(selected),elective_replacements=swaps,held_before=sorted(actual),exit_campaign=day in plan['exit_executions']))
        for f in fills[day]:
            if f['reason']!='modeled_delivered_share_sale':held[f['symbol']]+=f['signed_quantity']
    assert len(records)==len(clock)
    return expected.ffill().fillna(0.),records
