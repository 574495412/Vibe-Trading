"""Bounded genuine minute pilot; fixed cohort eligibility, no return computation."""
import os,sys,json,time
from pathlib import Path
from datetime import date,timedelta
from dotenv import dotenv_values
import pandas as pd
from common import HERE,ROOT,read,save,sha
sys.path.insert(0,str(ROOT/'agent'))
for k,v in dotenv_values(ROOT/'.env.longbridge-paper',interpolate=False).items():
 if k in {'LONGBRIDGE_APP_KEY','LONGBRIDGE_APP_SECRET','LONGBRIDGE_ACCESS_TOKEN'} and v:os.environ[k]=v
os.environ['VIBE_TRADING_DATA_CACHE']='false'
from backtest.loaders.longbridge import LongbridgeLoader
import exchange_calendars as xcals

def main():
 base=HERE.parent/'github_candidates_20261110_v1/runtime/inputs_v3/US/inputs'
 prepared=read(HERE.parent/'github_candidates_20261110_v1/runtime/inputs_v3/prepared.json')
 cfg=read(prepared['markets']['US']['base_config'])
 members=pd.read_csv(HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv',nrows=0).columns[1:]
 # Prior close <13 is a conservative superset for the original positive-gap
 # price screen; no filter on the later daily high, volume or realized returns.
 names=[]
 for s in members:
  f=pd.read_csv(base/(s+'.csv'),index_col=0,parse_dates=True)
  if f.close.loc['2026-08-28':'2026-09-29'].lt(13).any() and f.index.max()>=pd.Timestamp('2026-09-01'):names.append(s)
 out=HERE/'runtime/minute_pilot_v1';out.mkdir(parents=True,exist_ok=False)
 plan={'scope':'Original 495-name cohort conservative low-price superset; latest complete frozen month 2026-09. Limited engineering/relationship evidence, not long-period profitability or full source reproduction.',
  'symbols':names,'fetch_start':'2026-08-25','start':'2026-09-01','end':'2026-09-30','interval':'1m','feed':'Longbridge regular-session historical candles NoAdjust','source_limit':'No 1-second updates, premarket startup snapshot or historical limit-order queue. Any minute-close/next-open account is a labeled adaptation.',
  'loader_sha256':sha(ROOT/'agent/backtest/loaders/longbridge.py'),'known_data_issues':'No forward-filled stale bars accepted; require exact scheduled regular-session grid before use','new_minute_account_outcomes_seen':0}
 save(out/'protocol.json',plan);loader=LongbridgeLoader();rows=[]
 cal=xcals.get_calendar('XNYS',start='2026-08-01',end='2026-10-02')
 for s in names:
  parts=[];errors=[];cursor=date(2026,8,25)
  while cursor<=date(2026,9,30):
   end=min(cursor+timedelta(days=13),date(2026,9,30))
   try:
    f=loader.fetch([s],str(cursor),str(end),interval='1m').get(s)
    if f is not None and not f.empty:parts.append(f)
   except Exception as exc:errors.append({'start':str(cursor),'end':str(end),'error_type':type(exc).__name__})
   cursor=end+timedelta(days=1)
  if not parts:rows.append({'symbol':s,'status':'missing','errors':errors});continue
  f=pd.concat(parts).sort_index();assert f.index.is_unique
  p=out/(s+'.csv');f.to_csv(p,index_label='date')
  expected=[]
  for day in cal.sessions_in_range('2026-08-25','2026-09-30'):
   expected.extend(pd.date_range(cal.session_open(day),cal.session_close(day),freq='min',inclusive='left').tz_localize(None))
  grid=pd.DatetimeIndex(expected);missing=grid.difference(f.index);extra=f.index.difference(grid)
  rows.append({'symbol':s,'path':str(p),'sha256':sha(p),'rows':len(f),'expected_regular_bars':len(grid),'missing_minutes':len(missing),'extra_minutes':len(extra),'positive_volume':int(f.volume.gt(0).sum()),'status':'grid_complete' if not len(missing) and not len(extra) and not errors else 'incomplete','errors':errors,'missing_by_session':pd.Series(missing.normalize()).value_counts().rename_axis('session').astype(int).to_dict() if False else {str(d.date()):int(n) for d,n in pd.Series(missing.normalize()).value_counts().items()}})
  save(out/'receipts.json',rows);print('MINUTE',len(rows),len(names),s,rows[-1]['status'],'missing',len(missing),flush=True)
 save(HERE/'minute_acquisition.json',{'protocol':str(out/'protocol.json'),'protocol_sha256':sha(out/'protocol.json'),'symbols':len(names),'receipts':rows,'account_returns_computed':False})
if __name__=='__main__':main()
