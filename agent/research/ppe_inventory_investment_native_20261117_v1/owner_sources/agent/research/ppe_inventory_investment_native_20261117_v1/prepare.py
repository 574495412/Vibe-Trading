"""Prepare strict native annual points and exact month lags; no account math."""
from collections import Counter
from pathlib import Path
import hashlib,json
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from common import HERE,read,save,sha,panel
from research.reported_shares_inputs_20261105_v1.build import filings
from backtest.loaders.annual_investment_inputs import index_annual_operating_filings,index_annual_investment_facts,annual_investment_snapshot,investment_one_year_inputs,TAGS
from src.factors.registry import Registry,RegistryError


def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()


def main():
 assert not(HERE/'runtime').exists()
 p=read(HERE/'protocol.json');freeze=read(HERE/'implementation_freeze.json')
 for group in ['files','inputs']:
  for path,h in freeze[group].items():assert sha(path)==h,path
 anchor=read(HERE/'sec_source_freeze.json')
 for path,h in anchor.items():assert sha(path)==h,path
 base=panel(p['inputs']['baseline']['path']);assert base.shape==(42,495)
 months=pd.period_range(base.index[0].to_period('M')-12,base.index[-1].to_period('M'),freq='M')
 cal=xcals.get_calendar('XNYS',start=months[0].start_time-pd.Timedelta(days=7),end=months[-1].end_time.normalize()+pd.Timedelta(days=7))
 dates=pd.DatetimeIndex([cal.sessions_in_range(m.start_time,m.end_time.normalize())[-1]for m in months]);assert len(dates)==54
 members=read(p['inputs']['members']['path'])['issuer_members'];identity={s[0]+'.US':cik for cik,s in members.items()if len(s)==1};assert base.columns.isin(identity).all()
 out=HERE/'runtime';(out/'issuers').mkdir(parents=True)
 frames={name:pd.DataFrame(np.nan,index=dates,columns=base.columns)for name in TAGS}
 dependencies={};counts=Counter();field_counts=Counter();future_rows=future_issuers=0
 for number,symbol in enumerate(base.columns,1):
  cik=identity[symbol];folder=HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/cik
  metadata=filings(folder,dependencies);facts_path=folder/'companyfacts.json';receipt=read(folder/'companyfacts.json.receipt.json')
  assert receipt['status']=='CAPTURED'and sha(facts_path)==receipt['sha256'];facts=read(facts_path);assert int(facts['cik'])==int(cik)
  dependencies[str(facts_path)]=receipt['sha256'];indexed=index_annual_investment_facts(facts);annuals=index_annual_operating_filings(metadata)
  states=[];proofs={}
  for day in dates:
   asof=cal.session_close(day);state=annual_investment_snapshot(annuals,indexed,asof=asof);key=digest(state);proofs[key]=state
   states.append(dict(decision=str(day.date()),symbol=symbol,asof=asof.isoformat(),proof_sha256=key));counts[state['status']+':'+state['reason']]+=1
   for field in TAGS:
    value=state[field]
    if value is not None:frames[field].at[day,symbol]=float(value)
    field_counts[field+':'+state.get('fields',{}).get(field,{}).get('status','unavailable_annual')]+=1
  cutoff=pd.Timestamp('2024-12-31');asof=cal.session_close(cutoff);original=annual_investment_snapshot(annuals,indexed,asof=asof)
  later=lambda row:bool(row.get('filed')and row['filed']>'2024-12-31')
  changed={k:[dict(row,val=10**30)if later(row)else row for row in rows]for k,rows in indexed.items()}
  truncated={k:[row for row in rows if not later(row)]for k,rows in indexed.items()}
  assert annual_investment_snapshot(annuals,changed,asof=asof)==original
  assert annual_investment_snapshot([row for row in annuals if pd.Timestamp(row['available_at'])<=asof],truncated,asof=asof)==original
  actual=sum(later(row)for rows in indexed.values()for row in rows);future_rows+=actual;future_issuers+=actual>0
  save(out/'issuers'/f'{cik}.json',dict(issuer_cik=cik,symbol=symbol,states=states,proofs=proofs,actual_future_fact_rows=actual,future_and_truncated_native_snapshots_equal=True))
  if number%100==0:print('NATIVE_INVESTMENT_ISSUERS',number,flush=True)
 for path in list(dependencies):
  receipt=Path(path).with_name(Path(path).name+'.receipt.json')
  if receipt.exists():dependencies[str(receipt)]=sha(receipt)
 for path,h in dependencies.items():assert path in anchor and anchor[path]==h,path
 save(out/'source_dependencies.json',dependencies)
 for field,value in frames.items():value.to_csv(out/('snapshots_'+field+'.csv'))
 inputs=investment_one_year_inputs(frames,base.index)
 for field,value in inputs.items():value.to_csv(out/(field.removeprefix('fund:')+'.csv'))
 reg=Registry()
 try:raw=reg.compute(p['factor_id'],inputs).where(base.notna())
 except RegistryError as error:
  save(HERE/'input_rejection.json',dict(error=str(error),source_input_status_counts=dict(counts),native_Registry_called=True,external_fallback_used=False));raise
 raw.to_csv(out/'raw.csv');base.where(raw.notna()).to_csv(out/'matched_baseline.csv');save(out/'registry_metadata.json',reg.get(p['factor_id']).meta)
 probes=[]
 for stop in base.index[[6,20,34]]:
  changed={k:v.copy()for k,v in inputs.items()}
  for value in changed.values():value.loc[value.index>stop]*=17
  altered=reg.compute(p['factor_id'],changed).where(base.notna()).loc[:stop]
  truncated_inputs=investment_one_year_inputs({k:v.loc[:stop]for k,v in frames.items()},base.index[base.index<=stop])
  for key in inputs:pd.testing.assert_frame_equal(inputs[key].loc[:stop],truncated_inputs[key],check_exact=True)
  prefix=reg.compute(p['factor_id'],truncated_inputs).where(base.loc[:stop].notna())
  pd.testing.assert_frame_equal(raw.loc[:stop],altered,check_exact=True);pd.testing.assert_frame_equal(altered,prefix,check_exact=True)
  probes.append(dict(cutoff=str(stop.date()),source_lag_cells_exact=sum(v.size for v in truncated_inputs.values()),raw_cells_each_comparison=prefix.size))
 save(out/'Registry_causal_probes.json',probes)
 save(HERE/'input_verification.json',dict(issuers=495,snapshot_months=54,stock_month_states=54*495,snapshot_status_counts=dict(counts),field_status_counts=dict(field_counts),raw_finite_cells=int(raw.notna().sum().sum()),minimum_raw_stocks=int(raw.notna().sum(axis=1).min()),maximum_raw_stocks=int(raw.notna().sum(axis=1).max()),actual_future_probe_issuers=495,issuers_with_actual_future_rows=future_issuers,actual_future_fact_rows_changed=future_rows,native_Registry_calls=7,new_market_SEC_dividend_action_requests=0,goal_complete=False))
 print('PREPARED_INVESTMENT',int(raw.notna().sum().sum()),flush=True)

if __name__=='__main__':main()
