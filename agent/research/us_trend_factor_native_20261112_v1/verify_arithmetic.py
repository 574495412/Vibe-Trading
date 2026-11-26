"""Independent fsum price-window and statsmodels OLS verification;no account model."""
from collections import defaultdict
from datetime import datetime,timezone
import bisect,math,json
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.linalg import qr
import yaml
import pyarrow.dataset as ds
from common import HERE,read,save,sha
LAGS=[3,5,10,20,50,100,200,400,600,800,1000]
def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')
def near(a,b,where,atol=2e-11,rtol=2e-10):
 if a is None or not math.isfinite(a):assert pd.isna(b),where
 else:assert math.isclose(a,b,abs_tol=atol,rel_tol=rtol),(where,a,b)

def main():
 out=HERE/'runtime/inputs_full_history';prep=read(out/'prepared.json');events=read(out/'unit_events.json');protocol=read(HERE/'protocol.json')
 save(HERE/'independent_check_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),scope='All native formation feature and partial-length cells,monthlyprice labels,independent libraryOLS,lagged means andRegistry dot products;no financial account simulations',prepared_sha256=sha(out/'prepared.json')))
 old=HERE.parent/'insider_bdx_completion_native_20261112_v1/runtime/inputs_reconciled/prepared.json';source=read(old)['markets']['US'];bridge=yaml.safe_load(open(source['bridge']))['sources'];grid=panel(HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv');dates=grid.index;codes=grid.columns
 ma={L:panel(out/f'ma_{L}.csv') for L in LAGS};length={L:panel(out/f'length_{L}.csv') for L in LAGS};target=panel(out/'training_price_returns.csv');monthly=target.index;end_offsets=[dates.get_loc(d) for d in monthly]
 by_split=defaultdict(list);by_bad=defaultdict(list)
 for e in events['pure_splits']:by_split[e['symbol']].append((pd.Timestamp(e['date']),e['ratio']))
 for e in events['nonordinary']:by_bad[e['symbol']].append(pd.Timestamp(e['date']))
 paths={e['symbol']:e['path'] for e in bridge};checked=partial=label_cells=0;max_feature_error=0.
 raw=ds.dataset(HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet').to_table(columns=['historical_symbol','date','nominal_candidate_close']).to_pandas();raw_groups={symbol:part for symbol,part in raw.groupby('historical_symbol')}
 ends=panel(out/'training_label_ends.csv').iloc[:,0]
 for i,d in enumerate(monthly):
  if i+1<len(monthly):assert pd.Timestamp(ends.loc[d])==monthly[i+1]
  else:assert pd.isna(ends.loc[d])
 for symbol in codes:
  p=paths[symbol];assert sha(p)==source['input_hashes'][p]
  part=raw_groups[symbol[:-3]];bydate={pd.Timestamp(row.date):(float(row.nominal_candidate_close) if pd.notna(row.nominal_candidate_close) else np.nan) for row in part.itertuples(index=False)};nominal=[bydate.get(d,np.nan) for d in dates];multiplier=1.;unit=[];split=sorted((d,r) for d,r in by_split[symbol] if dates[0]<=d<=dates[-1]);cursor=0
  for date,value in zip(dates,nominal):
   while cursor<len(split) and split[cursor][0]<=date:multiplier*=split[cursor][1];cursor+=1
   unit.append(value*multiplier if pd.notna(value) and math.isfinite(value) and value>0 else None)
  known=[i for i,x in enumerate(unit) if x is not None];first=known[0] if known else None
  bad={bisect.bisect_left(dates,d) for d in by_bad[symbol] if dates[0]<=d<=dates[-1]}
  for row,stop in enumerate(end_offsets):
   for L in LAGS:
    expected=None;n=0
    if first is not None and stop>=first and unit[stop] is not None:
     start=max(first,stop-L+1);n=stop-start+1;window=unit[start:stop+1]
     if not any(start<k<=stop for k in bad) and all(v is not None for v in window):expected=math.fsum(window)/len(window)/unit[stop]
    actual=ma[L].iat[row,ma[L].columns.get_loc(symbol)];near(expected,actual,(symbol,str(monthly[row]),L))
    assert length[L].at[monthly[row],symbol]==n
    if expected is not None:max_feature_error=max(max_feature_error,abs(expected-actual));partial+=n<L
    checked+=1
   if row+1<len(end_offsets):
    nxt=end_offsets[row+1];expected=None
    if (unit[stop] is not None and unit[nxt] is not None and nominal[stop]>=5 and nominal[nxt]>=5
        and not any(stop<k<=nxt for k in bad) and all(v is not None for v in unit[stop:nxt+1])):expected=unit[nxt]/unit[stop]-1
    near(expected,target.at[monthly[row],symbol],(symbol,'training target',str(monthly[row])));label_cells+=1
  assert pd.isna(target.iloc[-1][symbol])
 print('INDEPENDENT_FEATURES_AND_LABELS',checked,label_cells,max_feature_error,flush=True)
 coef=panel(out/'fitted_coefficients.csv');avg=panel(out/'averaged_coefficients.csv');forecast=panel(out/'all_monthly_forecasts.csv');eligible=panel(out/'nominal_price_eligible.csv');independent=pd.DataFrame(np.nan,index=monthly,columns=[str(L) for L in LAGS]);models=0;slopes_checked=0;max_coef_error=0.
 for i,day in enumerate(monthly[:-1]):
  x=pd.DataFrame({str(L):ma[L].loc[day] for L in LAGS});y=target.loc[day].where(eligible.loc[day].eq(True));complete=y.notna()&np.isfinite(x).all(axis=1)
  xx=x.loc[complete];yy=y.loc[complete]
  if len(xx)<2:assert coef.loc[day].isna().all();continue
  variable=[name for name in xx if xx[name].nunique()>1]
  if not variable:assert coef.loc[day].isna().all();continue
  values=np.array(xx[variable],dtype=float,order='C');scaled=values/np.linalg.norm(values,axis=0)
  _,r,pivot=qr(scaled,mode='economic',pivoting=True);d=np.abs(np.diag(r));cut=np.finfo(float).eps*max(scaled.shape)*max(d)
  chosen=[variable[j] for j in sorted(pivot[:sum(d>cut)].tolist())]
  design=sm.add_constant(xx[chosen],has_constant='add');fit=sm.OLS(yy,design).fit();expected={name:float(fit.params[name]) if name in chosen else 0. for name in x}
  for name,value in expected.items():
   actual=coef.at[day,name];near(value,actual,(str(day),'OLS',name),atol=2e-8,rtol=2e-8);max_coef_error=max(max_coef_error,abs(value-actual));slopes_checked+=1;independent.at[day,name]=value
  residual=yy.to_numpy()-fit.fittedvalues.to_numpy();assert np.max(np.abs(design.to_numpy().T@residual))<1e-6
  # Omitted columns must remain in the retained span,not create new predictors.
  if chosen:
   span=np.column_stack([np.ones(len(xx)),xx[chosen].to_numpy()]);projection=span@np.linalg.lstsq(span,xx.to_numpy(),rcond=1e-13)[0]
   assert np.max(np.abs(projection-xx.to_numpy()))<1e-8
  models+=1
 means_checked=forecast_cells=0;max_forecast_error=0.
 for i,day in enumerate(monthly):
  history=[d for d in monthly if (day.to_period('M')-12).start_time<=d<day]
  expected_avg={}
  for L in LAGS:
   vals=[independent.at[d,str(L)] for d in history if pd.notna(independent.at[d,str(L)])];expected_avg[L]=math.fsum(vals)/len(vals) if vals else None
   near(expected_avg[L],avg.at[day,str(L)],(str(day),'smoothed beta',L),atol=2e-8,rtol=2e-8);means_checked+=1
  for symbol in codes:
   values=[ma[L].at[day,symbol] for L in LAGS];expected=None
   if all(expected_avg[L] is not None and math.isfinite(v) and v>0 for L,v in zip(LAGS,values)) and eligible.at[day,symbol]:
    expected=math.fsum(expected_avg[L]*v for L,v in zip(LAGS,values))
   actual=forecast.at[day,symbol];near(expected,actual,(symbol,str(day),'forecast'),atol=1e-7,rtol=1e-7)
   if expected is not None:max_forecast_error=max(max_forecast_error,abs(expected-actual))
   forecast_cells+=1
 save(HERE/'independent_verification.json',dict(independent_formation_cells=checked,independent_partial_feature_cells=partial,training_price_return_cells=label_cells,OLS_months=models,OLS_slope_cells=slopes_checked,smoothed_slope_cells=means_checked,forecast_cells=forecast_cells,max_absolute_feature_error=max_feature_error,max_absolute_OLS_slope_error=max_coef_error,max_absolute_forecast_error=max_forecast_error,all_match=True,independent_implementation_not_independent_source=True,reference_solver='statsmodelsOLS and fsum,with pinned normalizedQRomission rule',no_financial_return_computation=True))
 print('INDEPENDENT_TREND_ARITHMETIC_COMPLETE',checked,models,forecast_cells,flush=True)
if __name__=='__main__':main()
