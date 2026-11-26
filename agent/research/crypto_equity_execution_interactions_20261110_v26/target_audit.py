"""Rebuild fixed interaction selections from actual holdings/native planning evidence."""
from collections import defaultdict
import json
import math
import numpy as np
import pandas as pd
from common import read,save


def audit_targets(row,run,cfg,data,targets):
    fills=defaultdict(list)
    for line in (run/'artifacts/fills.jsonl').read_text().splitlines():
        f=json.loads(line);fills[f['timestamp'][:10]].append(f)
    enabled=row['policy'] in {'adx_feasible','adx_feasible_buffer'}
    entry=defaultdict(list)
    if enabled:
        assert cfg['entry_feasibility'] and cfg['entry_feasibility_slot_weight']==.8/3
        for check in read(run/'artifacts/entry_feasibility.json'):entry[check['date']].append(check)
    held=defaultdict(float);last={};expected=pd.DataFrame(0.,index=targets.index,columns=targets.columns);decisions=[]
    for stamp in targets.index:
        day=str(stamp.date())
        if day in cfg['rebalance_mask']:
            eligible={};quality={}
            for symbol,f in data.items():
                i=f.index.get_loc(stamp);assert i>0;prior=f.iloc[i-1]
                if prior.active==1 and prior.core_member==1 and np.isfinite(prior.riskadj_score):
                    eligible[symbol]=prior.riskadj_score;quality[symbol]=prior.entry_adx14
            if enabled:
                checks={c['symbol']:c for c in entry[day]};assert set(checks)==set(eligible)
                allowed=set()
                for symbol,c in checks.items():
                    assert c['held_exempt']==(held[symbol]>1e-9)
                    if c['held_exempt']:
                        assert c['allowed'] and c['native_planned_quantity'] is None;allowed.add(symbol);continue
                    price=data[symbol].loc[stamp,'open']*(1+cfg['slippage_hk']);lot=cfg['hk_lot_sizes'][symbol]
                    qty=math.floor(c['open_equity']*(.8/3)/price/lot)*lot
                    assert c['slot_weight']==.8/3 and c['allowed']==(qty>0)
                    if qty>0:
                        assert c['native_planned_quantity']==qty and abs(c['native_execution_price']-price)<1e-9
                        assert abs(c['native_planned_fee']-max(cfg['hk_minimum_fee'],qty*price*cfg['hk_all_in_fee_bps']/10000))<1e-7
                        allowed.add(symbol)
                eligible={s:v for s,v in eligible.items() if s in allowed}
                eligible={s:v for s,v in eligible.items() if held[s]>1e-9 or (np.isfinite(quality[s]) and quality[s]>=25)}
            ranked=sorted(eligible,key=lambda s:(-eligible[s],s));old=[s for s in ranked if held[s]>1e-9][:3]
            if row['policy']=='adx_feasible_buffer':
                chosen=set(old);incoming=[s for s in ranked[:3] if s not in chosen];free=3-len(chosen);chosen.update(incoming[:free]);rank={s:i+1 for i,s in enumerate(ranked)}
                outside=[s for s in old if rank[s]>6]
                if len(chosen)==3 and len(incoming)>free and outside:
                    chosen.remove(max(outside,key=rank.__getitem__));chosen.add(incoming[free])
                assert all(rank[s]<=3 for s in chosen-set(old))
            elif row['policy']=='off' and len(ranked)<3:chosen=set()
            else:
                chosen=set(old[:max(0,len(old)-1)]);chosen.update([s for s in ranked if s not in chosen][:3-len(chosen)])
            assert len(set(old)-chosen)<=1 or (row['policy']=='off' and len(ranked)<3)
            if enabled:
                assert all(s in allowed and np.isfinite(quality[s]) and quality[s]>=25 for s in chosen if held[s]<=1e-9)
            last={s:.8/3 for s in chosen}
            decisions.append({'date':day,'selected':sorted(chosen),'actual_eligible_incumbents':old,'ADX_new_entries_only':enabled,'native_lot_feasibility_new_entries_only':enabled})
        expected.loc[stamp]=[last.get(s,0.) for s in expected]
        for f in fills[day]:held[f['symbol']]+=f['signed_quantity']
    error=float((targets-expected).abs().to_numpy().max());assert error<1e-12,(row['key'],error)
    save(run/'verified_target_selections.json',decisions)
    return {'max_target_error':error,'prior_close_ADX_rank_checked':True,'native_current_open_feasibility_checked':enabled,'actual_funded_holdings_only':True,'fixed_slot_cash_not_redistributed':True}
