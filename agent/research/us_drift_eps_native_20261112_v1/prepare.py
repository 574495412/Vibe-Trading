"""Reuse disclosed EPS inputs;native Registry arithmetic/diagnostics,no accounts."""
from pathlib import Path
from copy import deepcopy
from collections import Counter
from statistics import mean,stdev
import csv,json,math,shutil
import numpy as np
import pandas as pd
import exchange_calendars as xcals
import yaml
from common import HERE,ROOT,read,save,sha
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool

def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def scalar(series,i):
 def growth(j):
  return series[j]-series[j-12] if j>=12 and math.isfinite(series[j]) and math.isfinite(series[j-12]) else None
 def innovation(j):
  g=growth(j)
  if g is None:return None
  past=[growth(j-3*k) for k in range(1,9) if j-3*k>=0];past=[v for v in past if v is not None]
  return g-mean(past) if past else None
 u=innovation(i);past=[innovation(i-3*k) for k in range(1,9) if i-3*k>=0];past=[v for v in past if v is not None]
 sd=stdev(past) if len(past)>1 else None
 return (u/sd if u is not None and sd is not None and sd>1e-10 else None),len(past)

def main():
 protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
 for p,h in {**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes']}.items():assert sha(p)==h,p
 parent=HERE.parent/'clenow_pxd_completion_native_20261112_v1';prep=deepcopy(read(parent/'runtime/inputs_recent/prepared.json'));item=prep['markets']['US'];source=HERE.parent/'sue_native_20261106_v1';receipt=read(source/'eps_receipt.json')
 for p,h in {**receipt['sources'],**receipt['files']}.items():assert sha(p)==h,p
 issuer_eps=panel(source/'inputs/eps_snapshots.csv');members=read(source/'protocol.json')['issuer_members'];calendar=xcals.get_calendar('XNYS',start='2019-01-01',end='2027-01-01')
 codes=list(pd.read_csv(HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv',nrows=0).columns[1:]);assert len(codes)==495
 dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);index=issuer_eps.index
 eps=pd.DataFrame(np.nan,index=index,columns=codes);allowed=pd.DataFrame(False,index=index,columns=codes);counts=Counter();deps={**protocol['inputs'],**receipt['sources'],**receipt['files']}
 events=read(HERE.parent/'broad_price_units_20261105_v1/normalization_plan.json')['adjustment_histories_as_published'];clocks=0
 for cik,symbols in members.items():
  subset=[s+'.US' for s in symbols if s+'.US' in codes]
  if len(symbols)!=1 or len(subset)!=1:counts['not_single_class']+=1;continue
  symbol=subset[0];path=source/'inputs/issuers'/(cik+'.json');data=read(path);deps[str(path)]=sha(path);states=data['snapshots'];eps[symbol]=issuer_eps[cik]
  for i,day in enumerate(index):
   key=str(day.date());record=states[key];value=eps.at[day,symbol]
   if pd.isna(value):assert record['value'] is None;continue
   assert float(record['value'])==value
   assert pd.Timestamp(record['available_at'])<=calendar.session_close(day)+pd.Timedelta(minutes=5)
   assert 75<=(pd.Timestamp(record['period_end'])-pd.Timestamp(record['start'])).days+1<=105 and (day-pd.Timestamp(record['period_end'])).days<=183;clocks+=1
   # Source formula only reads the monthly3-step lattice up to60months back.
   history=[states[str(index[j].date())] for j in range(max(i-60,i%3),i+1,3) if pd.notna(eps.iloc[j][symbol])]
   earliest=min(r['start'] for r in history)
   blocked=any(earliest<=e['date']<=key for e in events.get(symbol[:-3],[]))
   allowed.at[day,symbol]=not blocked;counts['unit_blocked_snapshots']+=blocked
 registry=Registry();raw=registry.compute('core_sec_drift_eps_surprise',{'fund:basic_eps_snapshot':eps});qc=registry.compute('core_sue_monthly',{'fund:basic_eps_snapshot':eps})
 checked=0;historical_counts=Counter()
 for c in codes:
  values=eps[c].to_list()
  for i,d in enumerate(index):
   expected,n=scalar(values,i);observed=raw.at[d,c]
   if expected is None:assert pd.isna(observed)
   else:assert math.isclose(expected,observed,rel_tol=1e-9,abs_tol=1e-10),(c,d,expected,observed);checked+=1
   if d in dates and pd.notna(observed):historical_counts[n]+=1
 pivot=pd.Timestamp('2024-12-31');changed=eps.copy();changed.loc[index>pivot]*=-17
 pd.testing.assert_frame_equal(raw.loc[:pivot],registry.compute('core_sec_drift_eps_surprise',{'fund:basic_eps_snapshot':changed}).loc[:pivot],check_exact=True)
 pd.testing.assert_frame_equal(raw.loc[:pivot],registry.compute('core_sec_drift_eps_surprise',{'fund:basic_eps_snapshot':eps.loc[:pivot]}),check_exact=True)
 bridge=yaml.safe_load(Path(item['bridge']).read_text());baseline=pd.DataFrame({e['symbol']:panel(e['path']).score_monthly_baseline.reindex(dates) for e in bridge['sources']}).reindex(columns=codes)
 admitted=raw.reindex(dates).where(allowed.reindex(dates)&baseline.notna());qc=qc.reindex(dates).where(allowed.reindex(dates)&baseline.notna());coverage=baseline.where(admitted.notna())
 base_rank=baseline.rank(axis=1,pct=True);drift_rank=admitted.rank(axis=1,pct=True);blend=(.75*base_rank+.25*drift_rank).where(admitted.notna(),base_rank)
 assert blend.notna().equals(baseline.notna()) and admitted.notna().equals(coverage.notna())
 out=HERE/'runtime/inputs_recent';out.mkdir();raw.to_csv(out/'raw_drift.csv');eps.to_csv(out/'eps.csv');allowed.to_csv(out/'unit_admission.csv')
 policies=dict(baseline=baseline,drift_source=admitted,coverage_control=coverage,blend=blend)
 for name,f in policies.items():f.to_csv(out/(name+'.csv'))
 raw.reindex(dates).to_csv(out/'source_scores.csv')
 labels=panel(HERE.parent/'multifactor_50_rd_20261111_v1/runtime/features/labels.csv').reindex(index=dates,columns=codes);receipts=[]
 for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
  folder=out/'diagnostics'/split;folder.mkdir(parents=True);labels.reindex(subset).to_csv(folder/'returns.csv')
  for name,frame in {**policies,'qc_formula_diagnostic':qc}.items():
   f=folder/(name+'.csv');frame.reindex(subset).where(labels.reindex(subset).notna()).to_csv(f)
   result=json.loads(FactorAnalysisTool().execute(factor_csv=str(f),return_csv=str(folder/'returns.csv'),output_dir=str(folder/name),n_groups=5));receipts.append(dict(split=split,factor=name,result=result));assert result['status']=='ok',result
 save(out/'factor_receipts.json',receipts)
 entries=[]
 for old in bridge['sources']:
  entry=deepcopy(old);symbol=old['symbol'];dest=out/(symbol+'.csv');fields=['score_monthly_drift_source','score_monthly_coverage_control','score_monthly_blend']
  with open(old['path'],newline='') as a,dest.open('w',newline='') as b:
   reader=csv.DictReader(a);writer=csv.DictWriter(b,fieldnames=reader.fieldnames+fields);writer.writeheader()
   for row in reader:
    day=pd.Timestamp(row[reader.fieldnames[0]])
    for field,policy in zip(fields,['drift_source','coverage_control','blend']):
     value=policies[policy].at[day,symbol] if day in dates and symbol in codes else np.nan;row[field]=repr(float(value)) if pd.notna(value) else ''
    writer.writerow(row)
  with open(old['path'],newline='') as a,dest.open(newline='') as b:
   for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
  entry['path']=str(dest);entry['columns'].update({f:f for f in fields});entries.append(entry)
 (out/'data_bridge.yaml').write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False));shutil.copyfile(item['base_config'],out/'base_config.json')
 budget=pd.read_csv(item['budget_path'],float_precision='round_trip')
 for name in policies:budget[name]=budget.baseline
 budget.to_csv(out/'budget_schedule.csv',index=False)
 for field,name in [('bridge','data_bridge.yaml'),('base_config','base_config.json'),('budget_path','budget_schedule.csv')]:
  f=out/name;item[field]=str(f);item[{'bridge':'bridge_sha256','base_config':'base_config_sha256','budget_path':'budget_sha256'}[field]]=sha(f)
 item['input_hashes']={e['path']:sha(e['path']) for e in entries};item['score_policy']='baseline'
 verify=dict(scalar_formula_cells_checked=checked,EPS_snapshot_clocks_and_quarters_checked=clocks,known_historical_innovation_counts=dict(historical_counts),source_raw_finite_by_decision=raw.reindex(dates).notna().sum(axis=1).astype(int).to_dict(),admitted_by_decision=admitted.notna().sum(axis=1).astype(int).to_dict(),eligibility_baseline_blend_exact=True,source_coverage_control_masks_exact=True,future_input_perturbation_exact_prefix=True,truncated_history_exact_prefix=True,all_original_quote_strings_preserved=True,partial_source_history_disclosed=True,counts=dict(counts))
 for key in ['source_raw_finite_by_decision','admitted_by_decision']:verify[key]={str(d.date()):v for d,v in verify[key].items()}
 save(out/'input_verification.json',verify);save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes={**deps,**read(HERE/'implementation_freeze.json')['source_hashes']},markets={'US':item}));shutil.copyfile(HERE/'protocol.json',out/'protocol.json')
 save(HERE/'registry_metadata.json',registry.get('core_sec_drift_eps_surprise').meta);save(HERE/'screen_summary.json',dict(calls=15,diagnostic_results=[dict(split=r['split'],factor=r['factor'],**r['result']) for r in receipts],input_verification=verify,goal_complete=False))
 print('PREPARED_EPS_DRIFT',checked,'scalar cells',clocks,'EPS clock checks,15native diagnostics',flush=True)
if __name__=='__main__':main()
