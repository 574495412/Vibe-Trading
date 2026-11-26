"""Retry missing volume and profile exact-label archive candidates; no account PnL."""
import os,sys,json,hashlib
from pathlib import Path
import pandas as pd
import pyarrow.dataset as ds
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'agent'));os.environ['VIBE_TRADING_DATA_CACHE']='false'
from backtest.loaders.yfinance_loader import DataLoader
from backtest.loaders.yfinance_loader import _to_yfinance_symbol

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,j):Path(p).write_text(json.dumps(j,indent=2,allow_nan=False)+'\n')
p=HERE/'runtime/supplement_daily_v1';rows=json.loads((p/'receipts.json').read_text());missing=[r['symbol'] for r in rows if r['status']=='missing']
frames=DataLoader().fetch(missing,'2020-01-01','2026-09-30',interval='1D')
retry=[]
for s,f in frames.items():
 path=p/'retry'/(s+'.csv');path.parent.mkdir(exist_ok=True);f.to_csv(path,index_label='date')
 retry.append({'symbol':s,'path':str(path),'sha256':sha(path),'rows':len(f),'positive_volume':int(f.volume.gt(0).sum()),'status':'downloaded'})
save(p/'retry_receipts.json',retry)
archive=HERE.parent/'high_quality_factors/data/multivenue_7291a3/us_equities_daily.parquet'
dataset=ds.dataset(archive,format='parquet');columns=['ticker','date','open','high','low','close','volume']
print('archive columns',dataset.schema.names,flush=True)
labels=[_to_yfinance_symbol(s) for s in missing]
f=dataset.to_table(columns=columns,filter=ds.field('ticker').isin(labels)).to_pandas()
profile=[]
for label,g in f.groupby('ticker', observed=True):
 g=g.sort_values('date');profile.append({'ticker':label,'rows':len(g),'positive_volume':int(g.volume.gt(0).sum()),'first':str(g.date.min()),'last':str(g.date.max()),'duplicates':int(g.date.duplicated().sum())})
save(HERE/'archive_volume_candidates.json',{'path':str(archive),'sha256':sha(archive),'scope':'exact labels only; not identity or data-rights admission; auxiliary source candidates','rows':profile,'retry_available':len(retry)})
print('retry available',len(frames),'nonempty archive labels',len(profile),flush=True)
save(HERE/'data_contract_correction.json',{'original_plan_sha256':sha(p/'download_plan.json'),'correction':'Native Yahoo loader uses auto_adjust=True. These OHLC are adjusted and cannot replace nominal execution quotes. Only volume is proposed as supplemental feature input; historical split-restatement/identity requires separate reconciliation, US capacity remains unverified. Original download plan mistakenly said unadjusted, preserved unchanged.','economic_outcomes_seen':0})
