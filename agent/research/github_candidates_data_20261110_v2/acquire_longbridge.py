"""Supplement missing daily volumes using configured quote-only native loader."""
import json,os,sys,hashlib,time
from pathlib import Path
from dotenv import dotenv_values
import pandas as pd
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT/'agent'))
for k,v in dotenv_values(ROOT/'.env.longbridge-paper',interpolate=False).items():
 if k in {'LONGBRIDGE_APP_KEY','LONGBRIDGE_APP_SECRET','LONGBRIDGE_ACCESS_TOKEN'} and v:os.environ[k]=v
os.environ['VIBE_TRADING_DATA_CACHE']='false'
from backtest.loaders.longbridge import LongbridgeLoader

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,j):Path(p).write_text(json.dumps(j,indent=2,allow_nan=False)+'\n')
def main():
 data=HERE/'runtime/supplement_daily_v1';rows=json.loads((data/'receipts.json').read_text());symbols=[r['symbol'] for r in rows if r['status']=='missing']
 out=HERE/'runtime/longbridge_daily_v1';out.mkdir(parents=True,exist_ok=False)
 save(out/'plan.json',{'symbols':symbols,'start':'2020-01-01','end':'2026-09-30','source':'native LongbridgeLoader NoAdjust, explicit known private quote configuration, no trade calls','loader_sha256':sha(ROOT/'agent/backtest/loaders/longbridge.py'),'credentials_copied_or_modified':False,'account_returns_seen_before_this_supplement':True,'rules_frozen_and_unchanged':True})
 loader=LongbridgeLoader();receipts=[]
 for s in symbols:
  try:
   frames=loader.fetch([s],'2020-01-01','2026-09-30',interval='1D');f=frames.get(s)
   if f is None or f.empty:raise ValueError('empty bars')
   p=out/(s+'.csv');f.to_csv(p,index_label='date')
   row={'symbol':s,'status':'downloaded','path':str(p),'sha256':sha(p),'rows':len(f),'positive_volume':int(f.volume.gt(0).sum()),'first':str(f.index[0].date()),'last':str(f.index[-1].date())}
  except Exception as exc:row={'symbol':s,'status':'missing','error_type':type(exc).__name__}
  receipts.append(row);save(out/'receipts.json',receipts)
  print('QUOTE_DAILY',len(receipts),len(symbols),s,row['status'],flush=True)
 save(HERE/'longbridge_acquisition.json',{'plan':str(out/'plan.json'),'receipts':str(out/'receipts.json'),'downloaded':sum(r['status']=='downloaded' for r in receipts),'missing':[r['symbol'] for r in receipts if r['status']=='missing']})
if __name__=='__main__':main()
