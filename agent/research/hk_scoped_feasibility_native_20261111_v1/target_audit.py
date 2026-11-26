"""Independent stock-dropout selection and sleeve targets from actual fills."""
from collections import defaultdict
import json
import math
import pandas as pd
from common import read


def expected_panel(row,prepared,protocol,data,targets,artifacts):
    rules=protocol['markets']['HK'];cal=prepared['calendars']['monthly'];clock=dict(zip(cal['executions'],cal['decisions'],strict=True))
    plan=read(prepared['portfolio_plan']);table=pd.read_csv(prepared['scores'][row['policy']]['path'],index_col=0,float_precision='round_trip')
    fills=defaultdict(list);actions=defaultdict(list)
    for line in (artifacts/'fills.jsonl').read_text().splitlines():
        f=json.loads(line);fills[f['timestamp'][:10]].append(f)
    for a in read(artifacts/'corporate_action_journal.json'):actions[a['processed_session']].append(a)
    cfg=read(artifacts.parent/'config.json')
    journal=defaultdict(dict)
    if row['policy'].endswith('_feasible'):
        assert set(cfg['entry_feasibility_symbols'])==set(plan['stock_members'])
        assert not cfg.get('hk_observed_halts') and cfg.get('leverage',1)==1
        for record in read(artifacts/'entry_feasibility.json'):
            assert record['symbol'] not in journal[record['date']]
            journal[record['date']][record['symbol']]=record
        assert set(journal)<=set(clock)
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
            actual={s for s,v in held.items() if v>1e-8};policy=row['policy'].removesuffix('_feasible');budget=rules['budget'];k=rules['top_k']
            values=table.loc[decision].dropna() if decision in table.index else pd.Series(dtype=float)
            if row['policy'].endswith('_feasible'):
                assert set(journal[day])==set(values.index)
                original=sorted(values.index,key=lambda s:(-values[s],s))
                # Native signal preparation normalizes gross strength to one
                # before lagging; selection rank is unchanged by that scale.
                strength_scale=max(1.,sum((len(data)+1-r)/len(data) for r in range(1,len(original)+1)))
                allowed=[]
                for rank,symbol in enumerate(original,1):
                    j=journal[day][symbol];exempt=symbol in actual
                    assert j['held_exempt']==exempt
                    assert abs(j['lagged_score']-(len(data)+1-rank)/len(data)/strength_scale)<1e-10
                    slot=budget/k/(1 if policy=='stock' else 2)
                    assert abs(j['slot_weight']-slot)<1e-12
                    lot=cfg['hk_lot_sizes'][symbol]
                    for change in cfg.get('hk_board_lot_reductions',[]):
                        if change['symbol'].lstrip('0')==symbol.lstrip('0') and change['effective_date']<=day:lot=change['new_lot']
                    bar=data[symbol].loc[date];price=float(bar['open'])*(1+cfg['slippage_hk'])
                    assert math.isfinite(price) and price>0 and bar['volume']>0
                    quantity=math.floor(slot*j['open_equity']/price/lot)*lot
                    feasible=exempt or quantity>0
                    assert j['allowed']==feasible,(day,symbol,j,quantity)
                    if exempt or not feasible:
                        assert j['native_planned_quantity'] is None
                    else:
                        assert abs(j['native_planned_quantity']-quantity)<1e-8
                        assert abs(j['native_execution_price']-price)<1e-8
                        assert abs(j['native_planned_fee']-max(cfg['hk_minimum_fee'],quantity*price*cfg['hk_all_in_fee_bps']/10000))<1e-7
                    if feasible:allowed.append(symbol)
                values=values.reindex(allowed)

            if day not in plan['exit_executions']:
                if policy=='benchmark':expected.at[date,'2800.HK']=1.
                elif policy in ['gold','gold_trend']:
                    if policy=='gold' or plan['gold_gate_by_execution'][day]:expected.at[date,'2840.HK']=budget
                else:
                    ordered=sorted(values.index,key=lambda s:(-values[s],s))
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
