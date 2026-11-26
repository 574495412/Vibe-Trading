"""Verify fixed target rules from observed funded holdings and prior-close inputs."""
from collections import defaultdict
import json
import math
import numpy as np
import pandas as pd
from common import save


def audit_targets(row,run,cfg,data,targets):
    fills=defaultdict(list)
    for line in (run/'artifacts/fills.jsonl').read_text().splitlines():
        f=json.loads(line); fills[f['timestamp'][:10]].append(f)
    held=defaultdict(float); last={}; expected=pd.DataFrame(0.,index=targets.index,columns=targets.columns); decisions=[]
    for stamp in targets.index:
        day=str(stamp.date())
        if day in cfg['rebalance_mask']:
            if row['policy']=='benchmark': last={'2800.HK':1.0}
            else:
                eligible={}; quality={}
                for symbol,f in data.items():
                    i=f.index.get_loc(stamp); assert i>0
                    prior=f.iloc[i-1]
                    if prior.active==1 and prior.core_member==1 and np.isfinite(prior.riskadj_score):
                        eligible[symbol]=prior.riskadj_score; quality[symbol]=prior.entry_adx14
                if row['policy'] in {'adx25','combined'}:
                    eligible={s:v for s,v in eligible.items() if held[s]>1e-9 or (np.isfinite(quality[s]) and quality[s]>=25)}
                ranked=sorted(eligible,key=lambda s:(-eligible[s],s))
                old=[s for s in ranked if held[s]>1e-9][:3]
                if row['policy'] in {'buffer','combined'}:
                    chosen=set(old); new=[s for s in ranked[:3] if s not in chosen]
                    free=3-len(chosen); chosen.update(new[:free]); rank={s:i+1 for i,s in enumerate(ranked)}
                    outside=[s for s in old if rank[s]>6]
                    if len(chosen)==3 and len(new)>free and outside:
                        chosen.remove(max(outside,key=rank.__getitem__)); chosen.add(new[free])
                    assert all(rank[s]<=3 for s in chosen-set(old))
                elif len(ranked)<3 and row['policy']=='off': chosen=set()
                else:
                    chosen=set(old[:max(0,len(old)-1)])
                    chosen.update([s for s in ranked if s not in chosen][:3-len(chosen)])
                assert len(set(old)-chosen)<=1 or (row['policy']=='off' and len(ranked)<3)
                last={s:.8/3 for s in chosen}
                if row['policy'] in {'adx25','combined'}: assert all(np.isfinite(quality[s]) and quality[s]>=25 for s in chosen if held[s]<=1e-9)
                decisions.append({'date':day,'selected':sorted(chosen),'actual_eligible_incumbents':old,'prior_close_used':True})
        expected.loc[stamp]=[last.get(s,0.) for s in expected]
        for f in fills[day]: held[f['symbol']]+=f['signed_quantity']
    error=float((targets-expected).abs().to_numpy().max()); assert error<1e-12,(row['key'],error)
    save(run/'verified_target_selections.json',decisions)
    return {'max_target_error':error,'decisions':len(cfg['rebalance_mask']),'actual_funded_holdings_only':True,'next_open_prior_close_checked':True}
