"""Independent arithmetic and source-clock checks of native minute fills and NAV."""
from collections import defaultdict
from pathlib import Path
import json,sqlite3,math
import pandas as pd
import numpy as np
import yaml
from common import HERE,read,save,sha

def main():
 result=read(HERE/'orb_results.json');summaries=[]
 for row in result['accounts']:
  run=Path(row['run_dir']);cfg=read(run/'config.json');a=run/'artifacts';receipt=read(run/'backtest_tool_receipt.json')
  assert row['status']=='ok' and row['bench']['status']=='recorded' and read(run/'state.json')['status']=='success'
  db=sqlite3.connect((run.parents[1]/'strategy_store.db').as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
  benches=db.execute('select * from bench_history where artifact_id=?',[row['artifact_id']]).fetchall();assert len(benches)==1 and benches[0]['run_dir']==str(run)
  data={s:pd.read_csv(a/('ohlcv_'+s+'.csv'),index_col=0,parse_dates=True) for s in cfg['codes']}
  nav=pd.read_csv(a/'equity.csv',index_col=0,parse_dates=True);fills=[json.loads(l) for l in (a/'fills.jsonl').read_text().splitlines()]
  cashj=read(a/'cash_account_journal.json');assert len(cashj)==len(nav)
  bytime=defaultdict(list)
  for f in fills:bytime[pd.Timestamp(f['timestamp'])].append(f)
  qty=defaultdict(float);cash=float(cfg['initial_cash']);pending=[];errors=[];casherrors=[];fees=0.;entries=[];allflat=True
  settle=pd.to_datetime(cfg['us_settlement_dates'])
  for i,(stamp,snapshot) in enumerate(nav.iterrows()):
   for f in bytime[stamp]:
    s=f['symbol'];q=f['signed_quantity'];assert q==round(q)
    reference=float(data[s].loc[stamp,'open']);price=reference*(1+np.sign(q)*cfg['slippage_us']);fee=max(abs(q)*price*cfg['us_commission'],cfg['us_minimum_fee'])
    assert abs(price-f['execution_price'])<1e-8 and abs(fee-f['fee'])<1e-7
    locked=sum(v for due,v in pending if stamp<=due)
    if q>0:
     assert cash-locked+1e-7>=q*price+fee
     local=stamp.tz_localize('UTC').tz_convert('America/New_York');minute=local.hour*60+local.minute-570
     assert 16<minute<=60
     prev=data[s].loc[data[s].index<stamp].iloc[-1];current_day=data[s].loc[:stamp-pd.Timedelta(minutes=1)]
     at_day=current_day.loc[current_day.index.tz_localize('UTC').tz_convert('America/New_York').date==local.date()]
     previous_days=current_day.loc[current_day.index.tz_localize('UTC').tz_convert('America/New_York').date<local.date()]
     assert len(previous_days)>0 and len(at_day)>=16
     assert 2<=prev.close<=13 and prev.close/previous_days.close.iloc[-1]-1>.04 and prev.close>at_day.high.iloc[:15].max() and at_day.volume.sum()>30000
     entries.append({'symbol':s,'timestamp':stamp.isoformat(),'quantity':q,'day_gain':float(prev.close/previous_days.close.iloc[-1]-1),'opening_high':float(at_day.high.iloc[:15].max())})
    else:
     assert qty[s]+q>=-1e-9
     due=settle[settle>stamp][0];pending.append((due,-q*price-fee))
    cash-=q*price+fee;qty[s]+=q;fees+=fee
   marked=sum(q*float(data[s].loc[stamp,'close']) for s,q in qty.items() if q>1e-9)
   errors.append(abs(cash+marked-snapshot.equity));locked=sum(v for due,v in pending if stamp<=due)
   assert cashj[i]['date']==str(stamp.date())
   casherrors.extend([abs(cash-cashj[i]['capital_including_claims']),abs(cash-locked-cashj[i]['available_cash'])])
   local=stamp.tz_localize('UTC').tz_convert('America/New_York')
   if local.hour==15 and local.minute==59:allflat &= all(abs(q)<1e-9 for q in qty.values())
  assert max(errors)<1e-6 and max(casherrors)<1e-6 and allflat and all(abs(q)<1e-9 for q in qty.values())
  path=np.r_[cfg['initial_cash'],nav.equity.to_numpy()];total=float(path[-1]/path[0]-1);dd=float((path/np.maximum.accumulate(path)-1).min())
  metrics=pd.read_csv(a/'metrics.csv').iloc[0];assert abs(total-metrics.total_return)<1e-10 and abs(dd-metrics.max_drawdown)<1e-10
  loaded=sum(len(f) for f in data.values());original=sum(len(pd.read_csv(x['path'])) for x in yaml.safe_load((run/'data_bridge.yaml').read_text())['sources'])
  summaries.append({**row,'verified':True,'total_return':total,'absolute_profit':float(path[-1]-path[0]),'max_drawdown':dd,'fill_count':len(fills),'closed_trades':int(metrics.trade_count),'fees':fees,'equity_rows':len(nav),'max_nav_error':max(errors),'max_cash_error':max(casherrors),'all_sessions_end_flat':bool(allflat),'entries_checked':entries,'source_rows':original,'native_rows_after_validation':loaded,'native_dropped_invalid_bars':original-loaded,'performance_qualified':False,'reason':'One month, four trades, conditional minute and market-open fill adaptation; no source seconds or limit queues'})
 save(HERE/'orb_verification.json',{'accounts':summaries,'independent_oos':False,'orders_submitted':0,'source_reproduction':False})
 print('ORB_AUDIT',len(summaries),'native fills',sum(x['fill_count'] for x in summaries),'net results',[(x['cost'],x['total_return']) for x in summaries],flush=True)
if __name__=='__main__':main()
