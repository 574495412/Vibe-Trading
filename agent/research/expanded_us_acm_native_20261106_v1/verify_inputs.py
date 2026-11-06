"""Independent scalar controls for the expanded ETF subset."""
import pandas as pd
import numpy as np
from common import HERE,read,save,sha,module

def expected_targets(candidate,inputs,calendar=None):
 mode=candidate['mode'];anchor=max(inputs.values(),key=len);idx=anchor.index
 months=set(idx[anchor.month_end.eq(1)]);decisions=set(idx[anchor.allocation_decision.eq(1)])
 history={s:[]for s in inputs};gates={s:0. for s in inputs};state={s:0. for s in inputs};rows=[]
 bench=next(s for s,f in inputs.items()if f.asset_role.iloc[0]==1)
 for d in idx:
  if d in months:
   for s,f in inputs.items():
    v=float(f.loc[d,'tri']);history[s].append(v);xs=history[s][-10:]
    if len(xs)==10 and all(np.isfinite(xs))and min(xs)>0:
     ma=sum(xs)/10
     if v>ma:gates[s]=1.
     elif v<ma:gates[s]=0.
    else:gates[s]=0.
  if d in decisions:
   if mode=='ACM':
    assert all(len(vs)>=13 for vs in history.values())
    scored={s:vs[-1]/vs[-13]-1 for s,vs in history.items()}
    chosen=sorted(scored,key=lambda s:(-scored[s],s))[:2]
    state={s:.5 if s in chosen else 0. for s in inputs}
   elif mode=='EQ3':state={s:1/3 for s in inputs}
   elif mode=='TREND3':state={s:gates[s]/3 for s in inputs}
   elif mode=='SWITCH3':state={s:gates[bench]if s==bench else(1-gates[bench])*gates[s]/2 for s in inputs}
   else:raise ValueError(mode)
  rows.append(state.copy())
 df=pd.DataFrame(rows,index=idx)
 return {s:df[s]for s in inputs}

def main():
 p=read(HERE/'protocol.json');prep=read(HERE/'prepared.json');signal=module('etf_signal_check',HERE/'signal_template.py');checks=0
 for market,c in p['markets'].items():
  inputs={r['symbol']:pd.read_csv(r['path'],index_col=0,parse_dates=True)for r in prep['prices']if r['symbol'].endswith('.'+market)}
  frozen=read(HERE/'inputs'/('decisions.json'if market=='US'else'decisions_HK.json'))
  for mode in c['names']:
   signal.MODE=mode;got=signal.SignalEngine().generate(inputs);expected=expected_targets({'mode':mode},inputs)
   for s in got:assert np.allclose(got[s],expected[s],atol=1e-10);checks+=len(got[s])
   for day,rec in frozen.items():
    for s in got:assert abs(got[s].loc[day]-rec['allocations'][mode]['weights'].get(s[:-3],0))<1e-10
   cut=list(frozen)[len(frozen)//2];past=signal.SignalEngine().generate({s:f.loc[:cut]for s,f in inputs.items()})
   for s in past:assert np.allclose(got[s].loc[:cut],past[s],atol=1e-10)
 save(HERE/'input_verification.json',{'scalar_target_checks':checks,'prefix_causality':True,'prepared_sha256':sha(HERE/'prepared.json')})
 print('verified',checks)
if __name__=='__main__':main()
