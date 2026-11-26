"""Independent source data/support and scalar source math; no owner calls."""
from math import fsum,sqrt
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from common import HERE,read,save,sha,panel


def complete(mask,span):
 sums=np.vstack([np.zeros((1,mask.shape[1]),dtype=np.int64),np.cumsum(mask.astype(int),axis=0)])
 out=np.zeros(mask.shape,dtype=bool);out[span-1:]=(sums[span:]-sums[:-span])==span
 return out


def percentile(values):
 order=sorted(range(len(values)),key=lambda i:values[i]);ranks=np.zeros(len(values));i=0
 while i<len(order):
  j=i+1
  while j<len(order)and values[order[j]]==values[order[i]]:j+=1
  for k in order[i:j]:ranks[k]=(i+1+j)/(2*len(order))
  i=j
 return ranks


def main():
 assert not(HERE/'independent_score_verification.json').exists()
 p=read(HERE/'protocol.json');out=HERE/'runtime';dates=pd.DatetimeIndex(read(out/'calendar.json')['union'])
 f={k:panel(out/(k+'.csv'))for k in ['open','high','low','close','volume']};days=f['close'].index;columns=f['close'].columns
 raw=ds.dataset(p['inputs']['nominal_source']['path']).to_table(columns=['historical_symbol','date','error']+['nominal_candidate_'+k for k in ['open','high','low','close']],filter=ds.field('historical_symbol').isin([s[:-3]for s in columns])).to_pandas()
 assert raw.error.isna().all();raw['date']=pd.to_datetime(raw.date);raw['symbol']=raw.historical_symbol+'.US'
 cells=0
 for name in ['open','high','low','close']:
  expected=raw.pivot(index='date',columns='symbol',values='nominal_candidate_'+name).astype(float).reindex(index=days,columns=columns).rename_axis(index=None,columns=None)
  pd.testing.assert_frame_equal(expected,f[name],check_exact=True);cells+=expected.size
 pd.testing.assert_frame_equal(panel(p['inputs']['volume']['path']).reindex_like(f['close']),f['volume'],check_exact=True)
 actual_unit=panel(out/'unit_boundaries.csv');units=np.zeros(f['close'].shape,dtype=bool)
 events=read(p['inputs']['unit_events']['path'])
 for e in events['pure_splits']+events['nonordinary']:
  day=pd.Timestamp(e['date'])
  if days[0]<=day<=days[-1]:units[days.searchsorted(day),columns.get_loc(e['symbol'])]=True
 assert np.array_equal(actual_unit.to_numpy(dtype=bool),units)
 a={k:v.to_numpy()for k,v in f.items()};valid=np.ones(units.shape,dtype=bool)
 for name in ['open','high','low','close']:valid &= np.isfinite(a[name])&(a[name]>0)
 valid &= a['high']>=a['low']
 for name in ['open','close']:valid &= (a[name]<=a['high']+a['high']*1e-10)&(a[name]>=a['low']-a['high']*1e-10)
 baseline=panel(p['inputs']['baseline']['path']);current=baseline.reindex(dates,method='ffill');pd.testing.assert_frame_equal(current,panel(out/'asof_baseline.csv'),check_exact=True)
 errors={};support_cells=finite_cells=latest_tie_cases=0
 for name,requirements in p['native_support'].items():
  span=requirements['close'];support=complete(valid,span)&complete(~units,span)
  np.testing.assert_array_equal(support[days.get_indexer(dates)],panel(out/(name+'_support.csv')).to_numpy(dtype=bool));support_cells+=len(dates)*len(columns)
  native=panel(out/(name+'.csv'));expected=pd.DataFrame(np.nan,index=dates,columns=columns)
  for day in dates:
   t=days.get_loc(day);cohort=np.flatnonzero(support[t]);values=[]
   for j in cohort:
    c=a['close'][:,j]
    if name=='alpha101_009':
     deltas=[float(c[k]-c[k-1])for k in range(t-4,t+1)]
     value=deltas[-1]if min(deltas)>0 or max(deltas)<0 else -deltas[-1]
    elif name=='alpha101_046':
     x=(c[t-20]-c[t-10])/10.-(c[t-10]-c[t])/10.
     value=-1. if x>.25 else 1. if x<0 else -(c[t]-c[t-1])
    else:
     transformed=[]
     for k in range(t-4,t+1):
      returns=[float(c[i]/c[i-1]-1.)for i in range(k-19,k+1)]
      mean=fsum(returns)/20
      base=sqrt(fsum((r-mean)**2 for r in returns)/19)if returns[-1]<0 else c[k]
      transformed.append(base*base)
     highest=max(transformed);hits=[i for i,v in enumerate(transformed)if v==highest]
     latest_tie_cases+=len(hits)>1;value=hits[-1]
    values.append(value)
   if name=='alpha101_001':values=percentile(values)-.5
   for j,value in zip(cohort,values,strict=True):
    if pd.notna(current.at[day,columns[j]]):expected.at[day,columns[j]]=value
  assert native.notna().equals(expected.notna()),name
  error=float((native-expected).abs().max().max());errors[name]=error
  tolerance=read(HERE/'independent_audit_plan.json')['source_score_tolerances'][name]
  assert error<=tolerance,(name,error,tolerance)
  finite_cells+=int(native.notna().sum().sum())
 save(HERE/'independent_score_verification.json',dict(original_OHLC_cells_exact=cells,original_volume_cells_exact=int(f['volume'].size),unit_mask_cells=int(units.size),source_support_cells=support_cells,finite_score_cells=finite_cells,maximum_score_errors=errors,latest_argmax_tie_cases=latest_tie_cases,source_native_functions_called=0,original_asof_eligibility_exact=True,actual_source_paper_followed=True,no_account_return_source=True))
 print('SCORES_VERIFIED',support_cells,finite_cells,errors,flush=True)

if __name__=='__main__':main()
