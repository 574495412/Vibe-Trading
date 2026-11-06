"""Independent scalar source-rule checks and native target readback support."""
import pandas as pd
import numpy as np
from common import HERE, R, read, save, sha, module


def expected_targets(candidate,inputs,calendar=None):
 mode=candidate['mode']; n=candidate['n'];budget=candidate['budget']
 if mode in ['EQ3','TREND3','SWITCH3']:
  other=module('scalar_etf_subset',R/'expanded_asset_mix_native_20261106_v1/verify_inputs.py')
  return other.expected_targets(candidate,{s:f for s,f in inputs.items()if f.asset_role.iloc[0]>0},calendar) | {s:pd.Series(0.,index=f.index)for s,f in inputs.items()if f.asset_role.iloc[0]==0}
 idx=max(inputs.values(),key=len).index
 months=idx[max(inputs.values(),key=len).month_end.eq(1)]
 decision=set(idx[max(inputs.values(),key=len).allocation_decision.eq(1)])
 symbols=sorted(inputs);assets={int(f.asset_role.iloc[0]):s for s,f in inputs.items()if f.asset_role.iloc[0]>0}
 hist={s:[]for s in assets.values()};gate={s:0. for s in hist};state={s:0.for s in symbols};rows=[]
 for day in idx:
  if day in months:
   for s in hist:
    v=float(inputs[s].loc[day,'tri']);hist[s].append(v)
    if len(hist[s])>=10 and all(np.isfinite(hist[s][-10:])) and min(hist[s][-10:])>0:
     ma=sum(hist[s][-10:])/10
     if v>ma:gate[s]=1.
     elif v<ma:gate[s]=0.
    else:gate[s]=0.
  if day in decision:
   legs={name:{s:0.for s in symbols}for name in ['REV','INCUMBENT','ORIGINAL','GOLD','BOND']}
   ranked=sorted([s for s in symbols if np.isfinite(inputs[s].loc[day,'score_rev'])],key=lambda s:(-inputs[s].loc[day,'score_rev'],s))
   if len(ranked)>=n:
    for s in ranked[:n]:legs['REV'][s]=budget/n
   for name,field in [('INCUMBENT','old_incumbent'),('ORIGINAL','old_original')]:
    for s in symbols:legs[name][s]=float(inputs[s].loc[day,field])
   legs['GOLD'][assets[2]]=gate[assets[2]];legs['BOND'][assets[3]]=gate[assets[3]]
   if mode in legs:state=legs[mode]
   elif mode in ['HIGH','MOM']:state=legs['ORIGINAL']
   elif mode in ['QQQ','2800']:state={s:float(s==assets[1])for s in symbols}
   elif mode=='EQ5':state={s:sum(legs[l][s]for l in legs)/5 for s in symbols}
   elif mode=='REGIME':
    names=['INCUMBENT','ORIGINAL','REV']if gate[assets[1]]else['GOLD','BOND']
    state={s:sum(legs[l][s]for l in names)/len(names)for s in symbols}
   elif mode=='ACM':
    scored={s:vs[-1]/vs[-13]-1 for s,vs in hist.items()if len(vs)>=13 and np.isfinite(vs[-1])and np.isfinite(vs[-13])and vs[-13]>0}
    selected=sorted(scored,key=lambda s:(-scored[s],s))[:2]if len(scored)>=2 else[]
    state={s:.5 if s in selected else 0.for s in symbols}
   else:raise ValueError(mode)
  rows.append(state.copy())
 f=pd.DataFrame(rows,index=idx)
 return {s:f[s].reindex(v.index).fillna(0)for s,v in inputs.items()}


def main():
 p=read(HERE/'protocol.json');prep=read(HERE/'prepared.json');signal=module('verify_expanded_signal',HERE/'signal_template.py')
 count=oldchecks=0
 for market,c in p['markets'].items():
  frames={r['symbol']:pd.read_csv(r['path'],index_col=0,parse_dates=True)for r in prep['prices']if r['symbol']in prep['markets'][market]['all_symbols']}
  if market=='HK':
   admitted=pd.read_csv(p['technical_repair']['source_corrected'],index_col=0,parse_dates=True)
   assert np.allclose(frames['2800.HK'].tri,admitted.total_return.reindex(frames['2800.HK'].index),atol=1e-12)
   assert frames['2800.HK'].tri.nunique()>1
  prev=read(R/'high52_momentum_native_20261106_v1/inputs'/('decisions.json'if market=='US'else'decisions_HK.json'))
  frozen=read(HERE/'inputs'/('decisions.json'if market=='US'else'decisions_HK.json'))
  for day,rec in frozen.items():
   for name in ['INCUMBENT','MOM'if market=='US'else'HIGH']:
    a,b=rec['allocations'][name]['weights'],prev[day]['allocations'][name]['weights'];assert set(a)==set(b) and all(abs(a[s]-b[s])<1e-12 for s in a);oldchecks+=1
  signal.N=c['n'];signal.BUDGET=c['budget']
  for name in c['names']:
   signal.MODE=name;actual=signal.SignalEngine().generate(frames)
   expected=expected_targets({'mode':name,'n':c['n'],'budget':c['budget']},frames)
   for s in actual:
    assert np.allclose(actual[s],expected[s],atol=1e-10),(market,name,s);count+=len(actual[s])
   # Prefix replay proves future price/score changes cannot rewrite earlier targets.
   cut=list(frozen)[len(frozen)//2]
   prefix={s:f.loc[:cut]for s,f in frames.items()};past=signal.SignalEngine().generate(prefix)
   for s in past:assert np.allclose(actual[s].loc[:cut],past[s],atol=1e-10)
 save(HERE/'input_verification.json',{'independent_scalar_target_checks':count,'inherited_monthly_target_checks':oldchecks,'native_future_prefix_invariance':True,'prepared_sha256':sha(HERE/'prepared.json'),'before_account_returns':True})
 print('independent targets',count,'old controls',oldchecks)

if __name__=='__main__':main()
