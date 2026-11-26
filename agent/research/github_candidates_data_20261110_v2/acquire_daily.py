"""Acquire supplemental raw OHLCV through the native Yahoo loader; no signals."""
import os,sys,json,hashlib,time
from pathlib import Path
from datetime import datetime,timezone
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
os.environ['VIBE_TRADING_DATA_CACHE']='false'
sys.path.insert(0,str(ROOT/'agent'))
from backtest.loaders.yfinance_loader import DataLoader
from backtest.loaders.yfinance_loader import _to_yfinance_symbol
import pandas as pd

def save(p,j):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(j,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
 prior=HERE.parent/'github_candidates_20261110_v1'
 prep=json.loads((prior/'runtime/inputs_v3/prepared.json').read_text())
 cfg=json.loads(Path(prep['markets']['US']['base_config']).read_text())
 members=pd.read_csv(HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv',nrows=0).columns[1:].tolist()
 out=HERE/'runtime/supplement_daily_v1';out.mkdir(parents=True,exist_ok=False)
 plan={'frozen_at_utc':datetime.now(timezone.utc).isoformat(),'source':'native yfinance DataLoader, unadjusted OHLCV','symbols':members,'start':'2020-01-01','end':'2026-09-30','interval':'1D','previous_protocol_sha256':sha(prior/'protocol.json'),'source_sha256':sha(ROOT/'agent/backtest/loaders/yfinance_loader.py'),'scope':'Same frozen 495-name cohort; no replacement or survivor-only narrowing; unreturned names remain missing; data must reconcile before any signal or account run','symbols_are_not_permanent_ids':True}
 save(out/'download_plan.json',plan)
 receipts=[]
 loader=DataLoader()
 for offset in range(0,len(members),35):
  chunk=members[offset:offset+35];frames=loader.fetch(chunk,plan['start'],plan['end'],interval='1D')
  for symbol in chunk:
   f=frames.get(symbol)
   if f is None or f.empty:
    receipts.append({'symbol':symbol,'provider_symbol':_to_yfinance_symbol(symbol),'status':'missing'});continue
   path=out/'bars'/(symbol+'.csv');path.parent.mkdir(exist_ok=True);f.to_csv(path,index_label='date')
   receipts.append({'symbol':symbol,'provider_symbol':_to_yfinance_symbol(symbol),'status':'downloaded','path':str(path),'sha256':sha(path),'rows':len(f),'positive_volume':int(f.volume.gt(0).sum()),'first':str(f.index[0]),'last':str(f.index[-1])})
  save(out/'receipts.json',receipts);print('DOWNLOADED',offset+len(chunk),'of',len(members),'available',sum(r['status']=='downloaded' for r in receipts),flush=True)
 save(HERE/'daily_acquisition.json',{'plan':str(out/'download_plan.json'),'plan_sha256':sha(out/'download_plan.json'),'receipts':str(out/'receipts.json'),'downloaded':sum(r['status']=='downloaded' for r in receipts),'missing':[r['symbol'] for r in receipts if r['status']=='missing'],'new_account_outcomes':0})
if __name__=='__main__':main()
