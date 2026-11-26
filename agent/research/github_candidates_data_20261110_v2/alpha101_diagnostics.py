"""Reuse three fixed native formula factors; no outcome-based blend or account simulator."""
from pathlib import Path
import sys,json
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from common import HERE,ROOT,read,save,sha
sys.path.insert(0,str(ROOT/'agent'))
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
from src.factors.horizon_research import decision_calendar,forward_labels
from scipy.stats import spearmanr

def main():
 out=HERE/'runtime/alpha101_v1';out.mkdir(parents=True,exist_ok=False)
 protocol={'factors':['alpha101_006','alpha101_012','alpha101_026'],'signs':[1,1,1],'horizons':[5,21,63],
  'start':'2023-04-03','end':'2026-09-30','split':'2025-01-01','gate':'IC>=.03,IR>=.5,positive>=.55,n>=12 in full and replay at same predeclared horizon; not multiple-testing significance or independent OOS',
  'input_contract':'Nominal OHLC reconstructed from frozen published source factors plus inverse-restated share volume. Split handling/source vintage are conditional, not an exact adjusted-price textbook or all-market replication.',
  'new_outcomes_seen':0,'combination':'No blend if individual factors fail gates; no sign flips or threshold search'}
 save(out/'protocol.json',protocol)
 prep=read(HERE/'runtime/inputs_v3/prepared.json');cfg=read(prep['markets']['US']['base_config'])
 old=HERE.parent/'high52_momentum_native_20261106_v1/inputs/US'
 close=pd.read_csv(old/'total_return.csv',index_col=0,parse_dates=True)
 eligible=pd.read_csv(old/'eligible.csv',index_col=0,parse_dates=True).reindex(index=close.index,method='ffill').reindex(columns=close.columns).fillna(False).astype(bool)
 path=HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet'
 fields=['open','high','low','close'];columns=['historical_symbol','date','error']+['nominal_candidate_'+n for n in fields]
 frame=ds.dataset(path,format='parquet').to_table(columns=columns,filter=ds.field('historical_symbol').isin([s[:-3] for s in close])).to_pandas()
 assert frame.error.isna().all();frame['date']=pd.to_datetime(frame.date);frame['symbol']=frame.historical_symbol+'.US'
 panel={n:frame.pivot(index='date',columns='symbol',values='nominal_candidate_'+n).astype(float).reindex(index=close.index,columns=close.columns) for n in fields}
 volume=read(HERE/'restored_volume.json');panel['volume']=pd.read_csv(volume['panel'],index_col=0,parse_dates=True).reindex(index=close.index,columns=close.columns).where(lambda x:x>0)
 reg=Registry();scores={n:reg.compute(n,panel) for n in protocol['factors']}
 common=eligible.copy()
 for score in scores.values():common &= score.notna()
 receipts=[];max_error=0.
 for h in protocol['horizons']:
  decisions,_=decision_calendar(close.index,protocol['start'],h);positions=close.index.get_indexer(decisions);dates=close.index[positions[positions+h<len(close)]]
  labels=forward_labels(close,h,cfg['us_corporate_actions']).reindex(dates).where(common.reindex(dates))
  ends=pd.Series(close.index,index=close.index).shift(-h).reindex(dates)
  for split,mask in {'all':pd.Series(True,index=dates),'train':ends<pd.Timestamp(protocol['split']),'replay':pd.Series(dates>=pd.Timestamp(protocol['split']),index=dates)}.items():
   folder=out/str(h)/split;folder.mkdir(parents=True);rpath=folder/'returns.csv';labels.loc[mask].to_csv(rpath)
   for name,f in scores.items():
    fp=folder/(name+'.csv');f.reindex(dates).where(common.reindex(dates)&labels.notna()).loc[mask].to_csv(fp)
    result=json.loads(FactorAnalysisTool().execute(factor_csv=str(fp),return_csv=str(rpath),output_dir=str(folder/'artifacts/factor'/name),n_groups=5))
    if result['status']=='ok':
     x=pd.read_csv(fp,index_col=0,parse_dates=True);y=pd.read_csv(rpath,index_col=0,parse_dates=True);ics=pd.read_csv(folder/'artifacts/factor'/name/'ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
     for date,ic in ics.items():
      valid=x.loc[date].notna()&y.loc[date].notna();error=abs(spearmanr(x.loc[date,valid],y.loc[date,valid]).statistic-ic);assert error<1e-10;max_error=max(max_error,float(error))
    passed=result['status']=='ok' and result['ic_count']>=12 and result['ic_mean']>=.03 and result['ir']>=.5 and result['ic_positive_ratio']>=.55
    receipts.append({'factor':name,'horizon':h,'split':split,'result':result,'descriptive_gate':passed,'factor_csv_sha256':sha(fp),'return_csv_sha256':sha(rpath)})
 save(HERE/'alpha101_results.json',{'protocol_sha256':sha(out/'protocol.json'),'source_hashes':{str(path):sha(path),volume['panel']:volume['panel_sha256']},'receipts':receipts,'max_independent_IC_error':max_error,'no_new_combination_or_returns':True})
 print('ALPHA101',len(receipts),'calls','full passes',[(r['factor'],r['horizon']) for r in receipts if r['split']=='all' and r['descriptive_gate']],flush=True)
if __name__=='__main__':main()
