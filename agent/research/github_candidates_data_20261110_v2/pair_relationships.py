"""Native quantlib relationship pre-gate. No spread/account PnL or trade selection."""
from pathlib import Path
import sys,json,math
import numpy as np
import pandas as pd
from common import HERE,ROOT,save,read,sha
sys.path.insert(0,str(ROOT/'agent'))
from src.quantlib.timeseries import cointegration_test,find_hedge_ratio,compute_half_life,adf_test

def main():
 out=HERE/'runtime/pair_gate_v3';out.mkdir(parents=True,exist_ok=False)
 pairs=[('US','KO.US','PEP.US'),('US','XOM.US','CVX.US'),('US','JPM.US','BAC.US'),('HK','3988.HK','1398.HK'),('HK','0939.HK','1398.HK')]
 windows={'formation':['2020-01-01','2022-12-31'],'replay1':['2023-01-01','2024-12-31'],'replay2':['2025-01-01','2026-09-30']}
 protocol={'pairs':pairs,'windows':windows,'gate':'Both directions coint p<0.05/5=0.01 in each separate window, positive formation hedge ratio, formation half-life 2..60 observations, >=252 rows per window; no picking test winners','method':'native quantlib timeseries; five fixed economically related pairs are a local candidate set, not reproduction of all textbook ETF-stock pairs','prohibitions':'No return calculator, future exit filter or parameter retuning. A failed relationship gate prevents execution/account claims.'}
 save(out/'protocol.json',protocol)
 prior=HERE.parent/'horizon_regime_rd_20261107_v1/prepare.py';import importlib.util
 spec=importlib.util.spec_from_file_location('pair_input_loader',prior);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 panels={};hashes={}
 import pyarrow.dataset as ds
 path=HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet'
 names=['KO','PEP','XOM','CVX','JPM','BAC']
 f=ds.dataset(path,format='parquet').to_table(columns=['historical_symbol','date','nominal_candidate_close','error'],filter=ds.field('historical_symbol').isin(names)).to_pandas()
 assert f.error.isna().all()
 f['date']=pd.to_datetime(f.date);f['symbol']=f.historical_symbol+'.US';f['close']=f.nominal_candidate_close.astype(float)
 panels['US']=f.pivot(index='date',columns='symbol',values='close').sort_index();hashes[str(path)]=sha(path)
 parent=read(HERE.parent/'crypto_equity_causal_dividend_features_20261110_v23/features_prepared.json')
 frames={}
 for symbol,path in parent['native_paths'].items():
  assert sha(path)==parent['input_hashes'][path];hashes[path]=sha(path)
  frames[symbol]=pd.read_csv(path,index_col=0,parse_dates=True).close
 panels['HK']=pd.DataFrame(frames)
 # Use nominal series as an explicitly disclosed level-price relationship test;
 # these five pairs have no known split across their test windows.
 results=[]
 for market,y,x in pairs:
  record={'market':market,'y':y,'x':x,'windows':{}}
  for name,(start,end) in windows.items():
   f=panels[market][[y,x]].loc[start:end].dropna()
   if len(f)<252:
    record['windows'][name]={'status':'insufficient','rows':len(f)};continue
   forward=cointegration_test(f[y],f[x]);reverse=cointegration_test(f[x],f[y]);hedge=find_hedge_ratio(f[y],f[x]);
   # Native output uses hedge_ratio/intercept; keys retained in receipt.
   slope=hedge.get('hedge_ratio',hedge.get('beta'));intercept=hedge.get('intercept',0.)
   spread=f[y]-float(slope)*f[x]-float(intercept)
   half=compute_half_life(spread)
   record['windows'][name]={'status':'ok','rows':len(f),'forward':forward,'reverse':reverse,'hedge':hedge,
      'half_life':float(half) if math.isfinite(half) else None,'both_direction_bonferroni_pass':bool(forward['p_value']<.01 and reverse['p_value']<.01)}
  w=record['windows'];formation=w['formation'];record['relationship_admitted']=bool(all(v.get('both_direction_bonferroni_pass',False) for v in w.values()) and formation.get('half_life') is not None and 2<=formation['half_life']<=60 and formation.get('hedge',{}).get('hedge_ratio',0)>0)
  results.append(record)
 save(out/'results.json',results);save(HERE/'pair_relationships.json',{'protocol_sha256':sha(out/'protocol.json'),'source_hashes':hashes,'native_owner_sha256':sha(ROOT/'agent/src/quantlib/timeseries.py'),'pairs':results,'account_returns_computed':False,'financial_execution_requires_borrow_and_dual_leg_contract':True})
 print('PAIR_GATE',len(results),'admitted',sum(r['relationship_admitted'] for r in results),flush=True)
if __name__=='__main__':main()
