"""Supplement volume and causal native HK features; original nominal fills preserved."""
import argparse,importlib.util,json,sys
from pathlib import Path
from copy import deepcopy
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha
sys.path.insert(0,str(ROOT/'agent'))
from src.factors.registry import Registry
from src.factors.horizon_research import forward_labels

OLD=HERE.parent/'github_candidates_20261110_v1'
spec=importlib.util.spec_from_file_location('previous_factor_pilot',OLD/'prepare.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
ORIGINAL_LOADER = old.load_old()


def load_inputs(market):
 close,eligible,benchmark,config,raw,hashes=ORIGINAL_LOADER.load_inputs(market)
 config=deepcopy(config)
 if market=='US':
  receipt=read(HERE/'restored_volume.json');path=Path(receipt['panel']);assert sha(path)==receipt['panel_sha256']
  restored=pd.read_csv(path,index_col=0,parse_dates=True)
  hashes[str(path)]=sha(path);hashes[receipt['source_path']]=receipt['source_sha256']
  for symbol in raw:
   if symbol in restored:
    raw[symbol]=raw[symbol].copy();raw[symbol]['volume']=restored[symbol].reindex(raw[symbol].index)
  config['us_corporate_actions']=[e for e in config['us_corporate_actions'] if not(e['symbol']=='WBA.US' and e['date']=='2025-08-28')]
  config['us_corporate_actions'].append({'symbol':'WBA.US','date':'2025-08-28','kind':'merger','amount':11.45,
   'notice_date':'2025-03-06','last_trade_date':'2025-08-27','source':'https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2025-463',
   'us_contingent_merger_contract':True,'rights_id':'WBA_20250828_DAP','right_units_per_share':1,'right_max_cash':3,
   'right_scenario_mark':0,'right_transferable':False,'rights_source':'https://www.sycamorepartners.com/news-article/sycamore-partners-completes-acquisition-of-walgreens-boots-alliance',
   'valuation_scenario_source':'Frozen zero/contractual-ceiling sensitivity, not observed value; all cash and rights locked without payment proof'})
  config['us_corporate_actions']=[e for e in config['us_corporate_actions'] if not(e['symbol']=='AMCR.US' and e['date']=='2026-01-15' and e['kind']=='unsupported')]
  config['us_corporate_actions'].append({'symbol':'AMCR.US','date':'2026-01-15','kind':'split','priority':0,'ratio':0.2,
   'source':'https://www.amcor.com/media/news/amcor-completes-one-for-five-reverse-stock-split',
   'fractional_cash_in_lieu_contract':'Existing native modeled opening sale and settlement, not observed issuer payment'})
 else:
  parent=HERE.parent/'crypto_equity_causal_dividend_features_20261110_v23';prep=read(parent/'features_prepared.json');contract=read(parent/'feature_protocol.json')
  for p,d in prep['input_hashes'].items():assert sha(p)==d,p
  hashes.update(prep['input_hashes'])
  folder=Path(prep['features_path']);close=pd.read_csv(folder/'cash_reinvestment_feature.csv',index_col=0,parse_dates=True)[prep['members']]
  segments=pd.read_csv(folder/'segments.csv',index_col=0,parse_dates=True)[prep['members']]
  raw={s:pd.read_csv(path,index_col=0,parse_dates=True) for s,path in prep['native_paths'].items()}
  eligible=pd.DataFrame({s:raw[s].active.eq(1)&raw[s].core_member.eq(1) for s in close})
  # Histories spanning an unresolved action cannot be treated as continuous.
  eligible &= segments.eq(segments.shift(252)) & segments.ge(0)
  config.update(codes=list(raw),hk_dividend_contract='timed_v1',hk_dividend_fx_max_age_days=14,
   hk_dividend_fx_observations=read(contract['fx_path']),
   hk_corporate_actions=[r['technical_config'] for r in read(contract['dividend_configs_path'])]+contract['other_actions'])
  config['hk_unknown_cash_claim_value']='zero'
  for p in [contract['fx_path'],contract['dividend_configs_path'],str(parent/'feature_protocol.json'),str(parent/'features_prepared.json')]:hashes[p]=sha(p)
 return close,eligible,benchmark,config,raw,hashes


def factors(close,volume,eligible,market,registry):
 panel={'close':close,'volume':volume.where(volume.gt(0)),'cash_dividend':close*0,'split_ratio':close*0+1}
 names=['qlib158_ma20','qlib158_std20','core_momentum_252_21','qlib158_vma20']
 signs=read(HERE/'protocol.json')['directions'];scores={n:registry.compute(n,panel)*signs[n] for n in names}
 price_common=eligible & scores['qlib158_ma20'].notna() & scores['qlib158_std20'].notna() & scores['core_momentum_252_21'].notna()
 volume_common=price_common & volume.gt(0).rolling(20,min_periods=20).sum().eq(20) & scores['qlib158_vma20'].notna()
 def blend(names,mask):return sum(scores[n].where(mask).rank(axis=1,pct=True,method='average') for n in names)/len(names)
 result={n:v.where(volume_common if n=='qlib158_vma20' else price_common) for n,v in scores.items()}
 result['price2']=blend(['qlib158_ma20','qlib158_std20'],price_common)
 result['momentum']=blend(['core_momentum_252_21'],price_common)
 result['full3']=blend(['qlib158_ma20','qlib158_std20','qlib158_vma20'],volume_common)
 if market=='US':result['momentum_volume']=blend(['core_momentum_252_21'],volume_common)
 return result


def labels(close,horizon,events):
 if not any('declared_currency' in e for e in events):return forward_labels(close,horizon,events)
 from backtest.dividend_features import dividend_holding_labels
 parent=read(HERE.parent/'crypto_equity_causal_dividend_features_20261110_v23/feature_protocol.json')
 prep=read(HERE.parent/'crypto_equity_causal_dividend_features_20261110_v23/features_prepared.json')
 fx=read(parent['fx_path']);result={}
 for s in close:
  f=pd.read_csv(prep['native_paths'][s],index_col=0,parse_dates=True)
  result[s]=dividend_holding_labels(f,symbol=s,events=[e for e in events if e['symbol']==s and e['kind']=='dividend'],fx_observations=fx,horizon=horizon,
    non_dividend_events=[e for e in events if e['symbol']==s and e['kind']!='dividend'],max_fx_age_days=14).values
 return pd.DataFrame(result)


def main():
 # Reuse the existing owning orchestration, replacing preparation only.
 old.HERE=HERE
 old.load_old=lambda:type('SupplementedInputs',(),{'load_inputs':staticmethod(load_inputs)})()
 old.factors=factors;old.forward_labels=labels
 old.main()
 if (HERE/'screen_summary.json').exists():
  s=read(HERE/'screen_summary.json')
  s['data_quality']['US']['full3_status']='ALL_ORIGINAL_COHORT_VOLUME_RESTORED_SOURCE_UNIT_SCENARIO'
  s['data_quality']['HK']['feature_clock']='Native TimedDividends causal feature, segment mask and holding labels; issuer-date cash scenario, broker receipt unverified'
  save(HERE/'screen_summary.json',s)

if __name__=='__main__':main()
