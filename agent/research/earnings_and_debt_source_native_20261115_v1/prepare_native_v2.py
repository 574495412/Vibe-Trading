"""Native quarter inputs and Registry features;no independent portfolio engine."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
from copy import deepcopy
import hashlib,json,shutil
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.sec_quarterly_income import quarterly_parent_income_records,select_parent_income_snapshot,TAG
from research.reported_shares_inputs_20261105_v1.build import filings
from src.factors.registry import Registry
from src.factors.zoo.core.parent_continuing_income_streak import FIELDS

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
 assert not(HERE/'runtime_v2').exists()
 assert read(HERE/'checks_v3_process_receipt.json')['actual_exit_code']==0
 protocol=read(HERE/'research_protocol.json');dependencies={}
 for item in protocol['inputs'].values():assert sha(item['path'])==item['sha256'];dependencies[item['path']]=item['sha256']
 for receipt in read(HERE/'source_receipts.json'):assert sha(receipt['path'])==receipt['sha256'];dependencies[receipt['path']]=receipt['sha256']
 dependencies.update(read(HERE/'input_dependencies.json'))
 for path,digest in dependencies.items():assert sha(path)==digest,path
 owner_names=['agent/backtest/loaders/sec_quarterly_income.py','agent/backtest/loaders/sec_quarterly_revenue.py','agent/src/factors/zoo/core/parent_continuing_income_streak.py','agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py','agent/tests/test_sec_quarterly_income.py','agent/tests/factors/test_parent_continuing_income_streak.py','agent/tests/factors/test_core_registry.py','agent/research/reported_shares_inputs_20261105_v1/build.py','agent/research/broad_universe_source_audit_20261105_v1/financial_coverage.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']
 owners={str(ROOT/name):sha(ROOT/name)for name in owner_names};owners.update({str(p):sha(p)for p in HERE.glob('*.py')});owners.update({str(HERE/n):sha(HERE/n)for n in ['research_protocol.json','checks_v3.xml','checks_v3.log']})
 save(HERE/'implementation_freeze_v2.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_new_native_quarter_snapshots_or_features=True,owner_hashes=owners,input_hashes=dependencies))
 out=HERE/'runtime_v2';out.mkdir();base=panel(protocol['inputs']['baseline']['path']);dates=base.index;codes=list(base.columns)
 assert len(dates)==42 and len(codes)==495 and dates[0]==pd.Timestamp('2023-03-31')and dates[-1]==pd.Timestamp('2026-08-31')
 cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2026-12-31');schedule=cal.schedule.loc['2020-03-01':'2026-08-31'];ends=schedule.groupby(schedule.index.to_period('M')).tail(1)
 monthly=pd.DataFrame(np.nan,index=ends.index,columns=codes);members=read(protocol['inputs']['issuer_members']['path'])['issuer_members'];counts=Counter();sources={};failures=[];probes=[];records_total=0
 cutoff=cal.session_close(pd.Timestamp('2024-12-31'))
 for number,(cik,symbols)in enumerate(sorted(members.items()),1):
  assert shutil.disk_usage(HERE).free>1024**3
  folder=HERE.with_name('broad_universe_source_audit_20261105_v1')/'sec_raw'/cik
  metadata=filings(folder,sources);path=folder/'companyfacts.json';receipt=read(path.with_name(path.name+'.receipt.json'))
  assert receipt['status']=='CAPTURED'and sha(path)==receipt['sha256'];sources[str(path)]=receipt['sha256'];facts=read(path);assert str(facts['cik']).zfill(10)==cik
  gaap=facts.get('facts',{}).get('us-gaap',{});subset=[s+'.US'for s in symbols if s+'.US'in codes]
  try:records=quarterly_parent_income_records(metadata,gaap)
  except(ValueError,TypeError)as error:
   failures.append(dict(cik=cik,error=type(error).__name__+':'+str(error)));records=[]
  snapshots={str(day.date()):select_parent_income_snapshot(records,ends.at[day,'close'])for day in ends.index};records_total+=len(records)
  for day,state in snapshots.items():
   counts[state['status']]+=1
   if state.get('value')is None:continue
   value=float(state['value'])
   if not np.isfinite(value):counts['unrepresentable_value']+=1;continue
   assert pd.Timestamp(state['available_at'])<=ends.at[pd.Timestamp(day),'close']
   assert state['source_tag']==TAG and 75<=(pd.Timestamp(state['period_end'])-pd.Timestamp(state['start'])).days+1<=105
   for symbol in subset:monthly.at[pd.Timestamp(day),symbol]=value
  future=[m for m in metadata if m.get('acceptanceDateTime')and pd.Timestamp(m['acceptanceDateTime']).tzinfo is not None and pd.Timestamp(m['acceptanceDateTime'])>cutoff]
  if records and future:
   ids={m['accessionNumber']for m in future};changed={TAG:deepcopy(gaap.get(TAG,{}))};affected=0
   for values in changed.get(TAG,{}).get('units',{}).values():
    for fact in values:
     if fact.get('accn')in ids:fact['val']=10**30;affected+=1
   modified=quarterly_parent_income_records(metadata,changed)
   short=quarterly_parent_income_records([m for m in metadata if m['accessionNumber']not in ids],gaap)
   expected=select_parent_income_snapshot(records,cutoff)
   assert select_parent_income_snapshot(modified,cutoff)==select_parent_income_snapshot(short,cutoff)==expected
   if affected:probes.append(dict(cik=cik,real_future_fact_rows=affected,native_snapshot_prefix_exact=True))
  compact={day:{k:v for k,v in state.items()if k!='source_rows'}for day,state in snapshots.items()}
  save(out/'issuers'/(cik+'.json'),dict(cik=cik,symbols=symbols,records=records,snapshots=compact))
  if number%100==0:print('NATIVE_INCOME_ISSUERS',number,dict(counts),flush=True)
 monthly.to_csv(out/'monthly_parent_income.csv');save(out/'decision_clocks.json',{str(d.date()):ends.at[d,'close'].isoformat()for d in ends.index})
 month_grid=monthly.copy();month_grid.index=month_grid.index.to_period('M');fields={}
 for lag,name in zip(range(0,37,3),FIELDS):
  data=month_grid.reindex(dates.to_period('M')-lag);data.index=dates;fields[name]=data
  data.to_csv(out/('income_lag'+str(lag)+'m.csv'))
 complete=pd.DataFrame(np.logical_and.reduce([np.isfinite(x.to_numpy())for x in fields.values()]),index=dates,columns=codes)&base.notna()
 coverage={str(day.date()):int(complete.loc[day].sum())for day in dates}
 save(HERE/'input_verification.json',dict(issuer_count=len(members),source_quarter_records=records_total,monthly_history_observations=len(monthly),statuses=dict(counts),metadata_error_issuers=len(failures),metadata_errors=failures,full13_input_coverage_by_decision=coverage,minimum_full_input_coverage=min(coverage.values()),native_future_issuer_probes=len(probes),real_future_fact_rows=sum(p['real_future_fact_rows']for p in probes),fully_observed_source_variant=True,raw_data_http_requests=0,financial_vintage_certified=False))
 save(out/'prefix_checks.json',probes);save(out/'source_dependencies.json',sources)
 registry=Registry();assert registry.health()['failed']==0 and len(registry.list(zoo='core'))==100
 raw=registry.compute(protocol['factor_id'],fields).where(base.notna())
 assert raw.notna().equals(complete)
 raw.to_csv(out/'raw.csv');save(out/'registry_metadata.json',registry.get(protocol['factor_id']).meta)
 # Independent scalar boundary calculation,not a second account engine.
 checked=0
 for i,day in enumerate(dates):
  for j,symbol in enumerate(codes):
   xs=[data.iat[i,j]for data in fields.values()]
   if not all(np.isfinite(v)for v in xs):assert pd.isna(raw.iat[i,j])or not base.notna().iat[i,j];continue
   if pd.isna(base.iat[i,j]):continue
   growth=[xs[k]-xs[k+4]for k in range(9)];value=0
   for length in range(1,9):
    if all(v>0 for v in growth[:length])and growth[length]<=0:value=length
   assert raw.iat[i,j]==value;checked+=1
 save(out/'feature_verification.json',dict(native_Registry=True,scalar_cells_checked=checked,source_boundary_default0_retained=True,coverage_min=min(coverage.values()),factor_distribution={str(int(k)):int(v)for k,v in raw.stack().value_counts().items()},new_factor_analysis_calls=0,new_accounts=0,goal_complete=False))
 for path,digest in {**owners,**dependencies,**sources}.items():assert sha(path)==digest,path
 partial=list((HERE/'runtime/issuers').glob('*.json'))
 for file in partial:assert sha(file)==sha(out/'issuers'/file.name),file
 save(HERE/'prepared.json',dict(status='native_income_inputs_and_Registry_complete',runtime_path=str(out),factor_id=protocol['factor_id'],coverage_min=min(coverage.values()),scalar_cells_checked=checked,source_hashes=len(sources),previous_partial_issuer_files_exact=len(partial),new_factor_analysis_calls=0,new_accounts=0,goal_complete=False))
 print('PREPARED_NATIVE_INCOME',checked,'feature cells;coverage_min',min(coverage.values()),'future_probes',len(probes),flush=True)
if __name__=='__main__':main()
