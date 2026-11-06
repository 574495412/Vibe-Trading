"""Admit source data and native factors/targets; never simulates an account."""
from datetime import datetime, timezone
import sys
import pandas as pd
import numpy as np
import exchange_calendars as xcals
from common import HERE, ROOT, R, read, save, sha, module
sys.path.insert(0,str(ROOT/'agent'))
from src.factors.registry import Registry


def yahoo(s):
 d=read(HERE/'sources'/(s+'_yahoo.json'))['chart']['result'][0]
 assert not d.get('events',{}).get('splits')
 idx=pd.to_datetime(d['timestamp'],unit='s',utc=True).tz_convert(d['meta']['exchangeTimezoneName']).tz_localize(None).normalize()
 f=pd.DataFrame(d['indicators']['quote'][0],index=idx).sort_index()
 assert f.index.is_unique
 div={datetime.fromtimestamp(v['date'],timezone.utc).date().isoformat():float(v['amount']) for v in d.get('events',{}).get('dividends',{}).values()}
 return f,div


def main():
 assert not (HERE/'prepared.json').exists()
 p=read(HERE/'protocol.json')
 for file,d in p['source_hashes'].items():assert sha(file)==d,file
 old=read(R/'high52_momentum_native_20261106_v1/prepared.json')
 older=read(R/'source_strategy_rd_20261106_v1/prepared.json')
 prices={}
 for r in old['prices']:
  assert sha(r['path'])==r['sha256']
  prices[r['symbol']]=pd.read_csv(r['path'],index_col=0,parse_dates=True)
 agg=next(r for r in older['prices'] if r['symbol']=='AGG.US');assert sha(agg['path'])==agg['sha256']
 prices['AGG.US']=pd.read_csv(agg['path'],index_col=0,parse_dates=True)
 events={m:list(rows)for m,rows in old['events'].items()}
 events['US'] += [{**e,'amount':e['amount']/0.7} for e in older['events']['US'] if e['symbol']=='AGG.US']
 q=read(R/'factor_etf_combinations_20261105_v1/data.json')
 qqq=pd.DataFrame.from_dict(q['prices']['QQQ'],orient='index').astype(float)
 qqq.index=pd.to_datetime(qqq.index);qqq=qqq.sort_index()
 div=pd.Series({d:float(v['amount'])for d,v in q['dividends']['QQQ'].items()});div.index=pd.to_datetime(div.index)
 qqq['total_return']=((qqq.close+div.reindex(qqq.index).fillna(0))/qqq.close.shift()).fillna(1).cumprod()
 prices['QQQ.US']=qqq
 g,gd=yahoo('GLD');assert not gd;g['total_return']=g.close/g.close.iloc[0];prices['GLD.US']=g
 quality={}
 for s,sec in [('2840.HK','02840'),('2819.HK','02819')]:
  rows=[]
  for year in range(2023,2027):rows+=read(HERE/'sources'/f'{sec}_tencent_{year}.json')['data']['hk'+sec]['day']
  t=pd.DataFrame([r[:6]for r in rows],columns=['date','open','close','high','low','volume']).set_index('date').astype(float)
  t.index=pd.to_datetime(t.index);t=t.sort_index();assert t.index.is_unique
  yf,dd=yahoo(s)
  both=t.join(yf,lsuffix='_t',rsuffix='_y',how='inner')
  good=both.close_y.gt(0)&both.close_t.gt(0)
  rel=((both.loc[good,'close_t']/both.loc[good,'close_y'])-1).abs()
  assert rel[good[good].index.intersection(both.index[both.volume_y.gt(0)])].max()<.003,(s,rel.nlargest())
  volumes=both[(both.volume_t>0)&(both.volume_y>0)]
  ratios=volumes.volume_t/volumes.volume_y
  assert .98<ratios.median()<1.02,(s,ratios.describe())
  quality[s]={'primary':'Tencentunadjusted','overlap_closes':int(good.sum()),'max_relative_close_difference':float(rel.max()),'median_volume_ratio':float(ratios.median()),'yahoo_missing_or_null_dates':[str(d.date())for d in t.loc[p['markets']['HK']['warmup_start']:p['markets']['HK']['end']].index if d not in yf.index or not np.isfinite(yf.loc[d,'close'])],'zero_volume_primary_sessions':int(t.volume.eq(0).sum()),'discrepancies_over_30bps':{str(d.date()):{'relative_difference':float(v),'yahoo_volume':float(both.loc[d,'volume_y']),'tencent_volume':float(both.loc[d,'volume_t'])}for d,v in rel[rel>.003].items()}}
  if s=='2840.HK':assert not dd
  t['dividend']=pd.Series(dd,dtype=float).set_axis(pd.to_datetime(list(dd))) .reindex(t.index).fillna(0) if dd else 0.
  t['total_return']=((t.close+t.dividend)/t.close.shift()).fillna(1).cumprod()
  if s=='2819.HK':t.loc[t.index<'2024-04-24','total_return']=np.nan
  for d,a in dd.items():events['HK'].append({'symbol':s,'date':d,'kind':'dividend','amount':a,'pay_date':None,'source':str(HERE/'sources'/(s+'_yahoo.json'))})
  prices[s]=t
 prep={'protocol_sha256':sha(HERE/'protocol.json'),'source_hashes':p['source_hashes'],'prices':[],'markets':{},'events':events,'calendars':old['calendars'],'hk_lots':{**old['hk_lots'],'2840.HK':1,'2819.HK':100},'quality':quality,'input_hashes':{},'decision_hashes':{},'allocator_sha256':sha(ROOT/'agent/src/quantlib/multi_asset_strategies.py')}
 registry=Registry();prep['factor_registry']=registry.health()
 signal=module('expanded_signal',HERE/'signal_template.py')
 native_prune_checks=0
 for market,c in p['markets'].items():
  cal=xcals.get_calendar('XNYS'if market=='US'else'XHKG',start='2020-01-01',end='2027-01-01').sessions
  idx=cal[(cal>=c['warmup_start'])&(cal<=c['end'])]
  months=pd.DatetimeIndex([d for d in idx if cal[cal.get_loc(d)+1].month!=d.month])
  first=cal[cal<pd.Timestamp(c['start'])][-1]
  decisions=months[(months>=first)&(months<pd.Timestamp(c['end']))]
  total=pd.read_csv(R/'high52_momentum_native_20261106_v1/inputs'/market/'total_return.csv',index_col=0,parse_dates=True)
  eligible=pd.read_csv(R/'high52_momentum_native_20261106_v1/inputs'/market/'eligible.csv',index_col=0,parse_dates=True).reindex(idx).ffill().fillna(False).astype(bool)
  scores=registry.compute('academic_strev',{'close':total}).reindex(idx).where(eligible)
  fdir=HERE/'inputs'/market/'factors';fdir.mkdir(parents=True,exist_ok=True)
  scores.reindex(decisions).to_csv(fdir/'REV.csv')
  # Existinglabels retain omissionofmaterialactions, ratherthan inventing returns.
  labels=pd.read_csv(R/'high52_momentum_native_20261106_v1/inputs'/market/'factors/returns.csv',index_col=0,parse_dates=True)
  labels.reindex(decisions).to_csv(fdir/'returns.csv')
  (HERE/'inputs'/market).mkdir(exist_ok=True)
  total.to_csv(HERE/'inputs'/market/'total_return.csv')
  previous=read(R/'high52_momentum_native_20261106_v1/inputs'/('decisions.json'if market=='US'else'decisions_HK.json'))
  original='MOM'if market=='US'else'HIGH'
  oldtargets={}
  for name in ['INCUMBENT',original]:
   a=pd.DataFrame({day:{s+'.'+market:float(v)for s,v in rec['allocations'][name]['weights'].items()}for day,rec in previous.items()}).T
   a.index=pd.to_datetime(a.index);oldtargets[name]=a.fillna(0).reindex(idx).ffill().fillna(0)
  assets=['QQQ.US','GLD.US','AGG.US']if market=='US'else['2800.HK','2840.HK','2819.HK']
  members=sorted(set(old['markets'][market]['all_symbols'])|set(assets))
  frames={}
  for s in members:
   f=prices[s][['open','high','low','close','volume']].reindex(idx).copy()
   f['score_rev']=scores[s]if s in scores else np.nan
   f['old_original']=oldtargets[original][s]if s in oldtargets[original]else 0.
   f['old_incumbent']=oldtargets['INCUMBENT'][s]if s in oldtargets['INCUMBENT']else 0.
   f['asset_role']=assets.index(s)+1 if s in assets else 0
   f['tri']=prices[s]['total_return'].reindex(idx)if s in assets else 1.
   f['month_end']=idx.isin(months).astype(int)
   f['allocation_decision']=idx.isin(decisions).astype(int)
   frames[s]=f
  for s in assets:
   assert frames[s][['open','high','low','close','volume']].loc[first:].notna().all().all(),(s,'incomplete evaluation prices')
   assert frames[s].tri.reindex(months[months<=first][-13:]).notna().all(),(s,'incomplete feature warmup')
  signal.N=c['n'];signal.BUDGET=c['budget']
  targets={}
  for name in c['names']:
   signal.MODE=name;targets[name]=pd.DataFrame(signal.SignalEngine().generate(frames))
  needed={s for t in targets.values()for s in t if t[s].ne(0).any()}|set(assets)
  needed|={e['child']for e in events[market]if e.get('child')and e['symbol']in needed}
  frames={s:f for s,f in frames.items()if s in needed}
  for name,expected in targets.items():
   signal.MODE=name;got=signal.SignalEngine().generate(frames)
   for s,v in got.items():assert np.allclose(v,expected[s],atol=1e-12);native_prune_checks+=len(v)
  frozen={str(d.date()):{'execution_session':str(cal[cal.get_loc(d)+1].date()),'allocations':{name:{'weights':{s[:-3]:float(t.loc[d,s])for s in t if t.loc[d,s]>0}}for name,t in targets.items()}}for d in decisions}
  save(HERE/'inputs'/('decisions.json'if market=='US'else'decisions_HK.json'),frozen)
  for s,f in frames.items():
   path=HERE/'inputs'/market/'prices'/(s+'.csv');path.parent.mkdir(exist_ok=True);f.to_csv(path,index_label='date')
   prep['prices'].append({'symbol':s,'path':str(path),'sha256':sha(path)})
  prep['markets'][market]={'all_symbols':sorted(needed),'stock_symbols':list(scores),'dates':[str(d.date())for d in decisions],'full_selection_universe':len(scores.columns),'executed_symbols':len(needed)}
 prep['input_hashes']={str(f):sha(f)for f in(HERE/'inputs').rglob('*.csv')}
 prep['decision_hashes']={str(f):sha(f)for f in(HERE/'inputs').glob('*.json')}
 prep['full_universe_pruning_target_checks']=native_prune_checks
 save(HERE/'prepared.json',prep)
 print({m:{k:v for k,v in r.items()if k not in ['all_symbols','stock_symbols','dates']}for m,r in prep['markets'].items()},'checks',native_prune_checks)

if __name__=='__main__':main()
