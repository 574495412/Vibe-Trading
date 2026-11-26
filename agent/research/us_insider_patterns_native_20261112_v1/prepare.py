"""Registry characteristic, native factor_analysis, and unchanged quote bridge."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime,timezone
import csv,json,math,shutil
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
from backtest.loaders.sec_insider_patterns import annual_actor_states,window_buyer_counts

def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
 protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
 implementation=read(HERE/'implementation_freeze.json')['source_hashes']
 for p,h in {**protocol['inputs'],**implementation,**read(HERE/'pattern_audit_plan.json')['dependencies']}.items():assert sha(p)==h,p
 independent=read(HERE/'independent_pattern_verification.json');assert independent['all_match'] and independent['raw_archives_checked']==31
 parent=HERE.parent/'clenow_pxd_completion_native_20261112_v1';prep=deepcopy(read(parent/'runtime/inputs_recent/prepared.json'));item=prep['markets']['US']
 for p,h in item['input_hashes'].items():assert sha(p)==h,p
 for field,key in [('bridge','bridge_sha256'),('base_config','base_config_sha256'),('budget_path','budget_sha256')]:assert sha(item[field])==item[key]
 dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);close_path=HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv';economic_close=panel(close_path).reindex(dates);codes=list(economic_close.columns);assert len(codes)==495
 counts=pd.read_parquet(HERE/'runtime/issuer_counts.parquet');members=read(HERE.parent/'sue_native_20261106_v1/protocol.json')['issuer_members']
 mapping={s+'.US':cik for cik,symbols in members.items() for s in symbols if s+'.US' in codes};assert len(mapping)==495
 pattern_issuer=counts.pivot(index='decision',columns='issuer',values='nonroutine_buyers');all_issuer=counts.pivot(index='decision',columns='issuer',values='classified_buyers')
 count_panels={}
 for key,issuer_panel in [('pattern_source',pattern_issuer),('all_buyers',all_issuer)]:
  count_panels[key]=pd.DataFrame({symbol:issuer_panel[cik].reindex(dates) for symbol,cik in mapping.items()},index=dates).reindex(columns=codes)
 bridge=yaml.safe_load(Path(item['bridge']).read_text());baseline=pd.DataFrame({e['symbol']:panel(e['path']).score_monthly_baseline.reindex(dates) for e in bridge['sources']}).reindex(columns=codes)
 registry=Registry();raw={};scalar_checks=0
 for key,count in count_panels.items():
  raw[key]=registry.compute('core_sec_insider_buyer_count',dict(close=economic_close,admitted_insider_buyers=count)).where(baseline.notna())
  for n,value in zip(count.to_numpy().ravel(),raw[key].where(baseline.notna()).to_numpy().ravel()):
   if pd.notna(n) and pd.notna(value):assert math.isclose(value,math.log1p(n),rel_tol=1e-15,abs_tol=1e-15);scalar_checks+=1
  cutoff=dates[21];changed=count.copy();changed.loc[dates>cutoff]+=123
  pd.testing.assert_frame_equal(raw[key].loc[:cutoff],registry.compute('core_sec_insider_buyer_count',dict(close=economic_close,admitted_insider_buyers=changed)).where(baseline.notna()).loc[:cutoff],check_exact=True)
  pd.testing.assert_frame_equal(raw[key].loc[:cutoff],registry.compute('core_sec_insider_buyer_count',dict(close=economic_close.loc[:cutoff],admitted_insider_buyers=count.loc[:cutoff])).where(baseline.loc[:cutoff].notna()),check_exact=True)
 assert raw['pattern_source'].notna().equals(raw['all_buyers'].notna())
 # Actual source-history prefix check, in addition to synthetic timing tests.
 events=pd.read_parquet(HERE/'runtime/pattern_events.parquet');amends=pd.read_parquet(HERE/'runtime/pattern_amendments.parquet');states=pd.read_parquet(HERE/'runtime/actor_states.parquet')
 events['owner_ids']=events.owner_ids.map(tuple);amends['owner_ids']=amends.owner_ids.map(tuple)
 family=dict(events=events,amendments=amends,coverage_start=pd.Timestamp('2019-01-01'),coverage_end=pd.Timestamp('2026-09-30'))
 cutoff=pd.Timestamp('2024-12-31 16:00',tz='America/New_York').tz_convert('UTC')
 truncated={**family,'events':events[events.available_at.le(cutoff)].copy(),'amendments':amends[amends.available_at.le(cutoff)].copy()}
 earlier=annual_actor_states(truncated,years=range(2022,2025));expected=states.loc[states.year.le(2024)].copy();expected['common_months']=expected.common_months.map(tuple)
 pd.testing.assert_frame_equal(earlier.reset_index(drop=True),expected.reset_index(drop=True),check_exact=True)
 prefix,_=window_buyer_counts(truncated,earlier,issuers=sorted(members),decisions=dates[dates.year<=2024])
 pd.testing.assert_frame_equal(prefix.reset_index(drop=True),counts.loc[counts.decision.dt.year.le(2024)].reset_index(drop=True),check_exact=True)
 base_rank=baseline.rank(axis=1,pct=True);pattern_rank=raw['pattern_source'].rank(axis=1,pct=True)
 policies=dict(baseline=baseline,pattern_source=raw['pattern_source'],all_buyers=raw['all_buyers'],blend=(.75*base_rank+.25*pattern_rank).where(raw['pattern_source'].notna(),base_rank))
 assert policies['blend'].notna().equals(baseline.notna())
 out=HERE/'runtime/inputs_checked';out.mkdir()
 for key,frame in count_panels.items():frame.to_csv(out/(key+'_counts.csv'))
 for key,frame in policies.items():frame.to_csv(out/(key+'.csv'))
 labels_path=HERE.parent/'multifactor_50_rd_20261111_v1/runtime/features/labels.csv';labels=panel(labels_path).reindex(index=dates,columns=codes);receipts=[]
 coverage=baseline.where(raw['pattern_source'].notna())
 for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
  folder=out/'diagnostics'/split;folder.mkdir(parents=True);y=labels.reindex(subset);y.to_csv(folder/'returns.csv')
  for name,frame in {**policies,'baseline_coverage_diagnostic':coverage}.items():
   file=folder/(name+'.csv');frame.reindex(subset).where(y.notna()).to_csv(file)
   result=json.loads(FactorAnalysisTool().execute(factor_csv=str(file),return_csv=str(folder/'returns.csv'),output_dir=str(folder/name),n_groups=5))
   receipts.append(dict(split=split,factor=name,result=result,factor_csv=str(file),return_csv=str(folder/'returns.csv')));assert result['status']=='ok',result
 save(out/'factor_receipts.json',receipts)
 entries=[];fields=['score_monthly_pattern_source','score_monthly_all_buyers','score_monthly_blend']
 for old in bridge['sources']:
  entry=deepcopy(old);symbol=old['symbol'];dest=out/(symbol+'.csv')
  with open(old['path'],newline='') as a,dest.open('w',newline='') as b:
   reader=csv.DictReader(a);writer=csv.DictWriter(b,fieldnames=reader.fieldnames+fields);writer.writeheader()
   for row in reader:
    day=pd.Timestamp(row[reader.fieldnames[0]])
    for field,key in zip(fields,['pattern_source','all_buyers','blend']):
     value=policies[key].at[day,symbol] if day in dates and symbol in codes else np.nan;row[field]=repr(float(value)) if pd.notna(value) else ''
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
 verify=dict(**independent,scalar_formula_cells_checked=scalar_checks,source_and_control_masks_exact=True,baseline_blend_eligibility_exact=True,source_history_prefix_invariance_actual_dates=True,Registry_future_mutation_and_truncation_exact=True,all_original_quote_strings_preserved=True,all_budgets_unchanged=True,source_admitted_by_decision={str(d.date()):int(n) for d,n in raw['pattern_source'].notna().sum(axis=1).items()},positive_pattern_by_decision={str(d.date()):int(n) for d,n in raw['pattern_source'].gt(0).sum(axis=1).items()},zero_pattern_by_decision={str(d.date()):int(n) for d,n in raw['pattern_source'].eq(0).sum(axis=1).items()},issuer_wide_not_exact_security_class=True,open_market_and_natural_person_certified=False,historical_first_seen_certified=False)
 deps={**protocol['inputs'],**implementation,**read(HERE/'pattern_audit_plan.json')['dependencies']}
 for p in [HERE/'runtime/issuer_counts.parquet',HERE/'runtime/actor_states.parquet',HERE/'runtime/pattern_events.parquet',HERE/'runtime/pattern_amendments.parquet',HERE/'independent_pattern_verification.json',HERE/'pattern_input_summary.json',labels_path,close_path]:deps[str(p)]=sha(p)
 save(out/'input_verification.json',verify);save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}));shutil.copyfile(HERE/'protocol.json',out/'protocol.json')
 save(HERE/'registry_metadata.json',registry.get('core_sec_insider_buyer_count').meta)
 save(HERE/'screen_summary.json',dict(calls=len(receipts),diagnostic_results=[dict(split=r['split'],factor=r['factor'],**r['result']) for r in receipts],input_verification=verify,goal_complete=False))
 print('PREPARED_PATTERN_COUNTS',scalar_checks,'scalar cells',len(receipts),'native factor diagnostics',flush=True)

if __name__=='__main__':main()
