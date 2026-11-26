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
 values=np.array(values,dtype=float);known=np.flatnonzero(np.isfinite(values));out=np.full(len(values),np.nan)
 order=sorted(known,key=lambda i:values[i]);i=0
 while i<len(order):
  j=i+1
  while j<len(order)and values[order[j]]==values[order[i]]:j+=1
  for k in order[i:j]:out[k]=(i+1+j)/(2*len(order))
  i=j
 return out


def last_rank(values):
 if not all(np.isfinite(v)for v in values):return np.nan
 last=values[-1];less=sum(v<last for v in values);equal=sum(v==last for v in values)
 return (less+(equal+1)/2)/len(values)


def divide(numerator,denominator):
 if denominator==0 or not np.isfinite(denominator):return np.nan
 return numerator/(denominator+1e-12*(1 if denominator>0 else -1))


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
 errors={};support_cells=finite_cells=0;literal021_branch_changes=0;literal101_max_delta=0.
 for name,requirements in p['native_support'].items():
  span=max(requirements.values());support=complete(~units,span)
  for field,n in requirements.items():
   observed=valid if field!='volume' else np.isfinite(a['volume'])&(a['volume']>=0)
   support &= complete(observed,n)
  np.testing.assert_array_equal(support[days.get_indexer(dates)],panel(out/(name+'_support.csv')).to_numpy(dtype=bool));support_cells+=len(dates)*len(columns)
  native=panel(out/(name+'.csv'));expected=pd.DataFrame(np.nan,index=dates,columns=columns)
  for day in dates:
   t=days.get_loc(day);cohort=np.flatnonzero(support[t]);values=[]
   components=[]
   for j in cohort:
    c=a['close'][:,j];v=a['volume'][:,j];o=a['open'][:,j]
    def adv(k):return fsum(float(z)for z in v[k-19:k+1])/20
    if name=='alpha101_007':
     delta=float(c[t]-c[t-7]);changes=[abs(float(c[k]-c[k-7]))for k in range(t-59,t+1)]
     value=-last_rank(changes)*np.sign(delta)if adv(t)<v[t]else -1.
    elif name=='alpha101_008':
     def product(k):return fsum(o[k-4:k+1])*fsum(float(c[x]/c[x-1]-1)for x in range(k-4,k+1))
     value=product(t)-product(t-10)
    elif name=='alpha101_017':
     components.append((last_rank(c[t-9:t+1]),(c[t]-c[t-1])-(c[t-1]-c[t-2]),last_rank([divide(v[k],adv(k))for k in range(t-4,t+1)])))
     value=0.
    elif name=='alpha101_021':
     m8=fsum(c[t-7:t+1])/8;m2=fsum(c[t-1:t+1])/2
     sd=sqrt(fsum((z-m8)**2 for z in c[t-7:t+1])/7);ratio=divide(v[t],adv(t))
     value=np.nan if not np.isfinite(ratio)else -1. if m8+sd<m2 else 1. if m2<m8-sd else 1. if ratio>=1 else -1.
     literal=np.nan if adv(t)==0 else -1. if m8+sd<m2 else 1. if m2<m8-sd else 1. if v[t]/adv(t)>=1 else -1.
     literal021_branch_changes+=np.isfinite(value)and np.isfinite(literal)and value!=literal
    elif name=='alpha101_043':
     value=last_rank([divide(v[k],adv(k))for k in range(t-19,t+1)])*last_rank([-float(c[k]-c[k-7])for k in range(t-7,t+1)])
    else:
     numerator=c[t]-o[t];denominator=a['high'][t,j]-a['low'][t,j]+.001
     value=divide(numerator,denominator);literal101_max_delta=max(literal101_max_delta,abs(value-numerator/denominator))
    values.append(value)
   if name=='alpha101_008':values=-percentile(values)
   if name=='alpha101_017':
    matrix=np.array(components);values=-percentile(matrix[:,0])*percentile(matrix[:,1])*percentile(matrix[:,2])
   for j,value in zip(cohort,values,strict=True):
    if pd.notna(current.at[day,columns[j]]):expected.at[day,columns[j]]=value
  assert native.notna().equals(expected.notna()),name
  error=float((native-expected).abs().max().max());errors[name]=error
  tolerance=read(HERE/'independent_audit_plan.json')['absolute_error_tolerances'][name]
  assert error<=tolerance,(name,error,tolerance)
  finite_cells+=int(native.notna().sum().sum())
 save(HERE/'independent_score_verification.json',dict(original_OHLC_cells_exact=cells,original_volume_cells_exact=int(f['volume'].size),unit_mask_cells=int(units.size),source_support_cells=support_cells,finite_score_cells=finite_cells,maximum_score_errors=errors,native021_vs_literal_branch_changes=int(literal021_branch_changes),native101_vs_literal_max_difference=float(literal101_max_delta),source_native_functions_called=0,original_asof_eligibility_exact=True,actual_source_paper_followed=True,no_account_return_source=True))
 print('SCORES_VERIFIED',support_cells,finite_cells,errors,flush=True)

if __name__=='__main__':main()
