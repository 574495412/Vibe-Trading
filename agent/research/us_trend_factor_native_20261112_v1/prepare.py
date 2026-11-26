"""Native MAinputs/learner/Registry/factor_analysis;no independent account engine."""
from copy import deepcopy
from pathlib import Path
from collections import defaultdict,Counter
import csv,json,math,shutil
import numpy as np
import pandas as pd
import yaml
import pyarrow.dataset as ds
from common import HERE,ROOT,read,save,sha
from backtest.loaders.trend_ma_inputs import trend_monthly_inputs,TREND_HORIZONS
from src.quantlib.trend_forecast import lagged_trend_coefficients
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool

def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')

def source_label(value):
 if not value:raise ValueError('Known event source required')
 return value if isinstance(value,str) else json.dumps(value,sort_keys=True,ensure_ascii=False)

def main():
 protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
 for p,h in {**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes']}.items():assert sha(p)==h,p
 parent=HERE.parent/'insider_bdx_completion_native_20261112_v1';prior=read(parent/'runtime/inputs_reconciled/prepared.json');item=deepcopy(prior['markets']['US'])
 for path,h in item['input_hashes'].items():assert sha(path)==h,path
 for field,key in [('bridge','bridge_sha256'),('base_config','base_config_sha256'),('budget_path','budget_sha256')]:assert sha(item[field])==item[key]
 base=read(item['base_config']);bridge=yaml.safe_load(Path(item['bridge']).read_text());close_path=HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv';grid=panel(close_path);daily=grid.index;codes=grid.columns;assert len(codes)==495
 nominal_path=HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet';admission=read(HERE/'warmup_admission.json');assert sha(nominal_path)==admission['full_nominal_sha256']
 table=ds.dataset(nominal_path).to_table(columns=['historical_symbol','date','nominal_candidate_close'],filter=ds.field('historical_symbol').isin([s[:-3] for s in codes])).to_pandas()
 table['date']=pd.to_datetime(table.date);table['value']=table.nominal_candidate_close.map(lambda v:float(v) if pd.notna(v) else np.nan)
 nominal=table.pivot(index='date',columns='historical_symbol',values='value').rename(columns=lambda s:s+'.US').reindex(index=daily,columns=codes).rename_axis(index=None,columns=None)
 dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);baseline=pd.DataFrame(np.nan,index=dates,columns=codes);overlap_cells=0;max_overlap_relative_error=0.
 assert nominal.index[0]<dates[0]-pd.DateOffset(months=13)
 for source in bridge['sources']:
  if source['symbol'] not in codes:continue
  values=panel(source['path']);comparison=nominal[source['symbol']].reindex(values.index);mask=values.close.notna();assert comparison[mask].notna().all()
  relative=(comparison[mask]-values.close[mask]).abs().div(values.close[mask]);error=float(relative.max()) if len(relative) else 0.;assert error<1e-10;max_overlap_relative_error=max(max_overlap_relative_error,error);overlap_cells+=int(mask.sum())
  baseline[source['symbol']]=values.score_monthly_baseline.reindex(dates)
 # Separate pure-share unit assumptions from unknown/nonordinary price changes.
 raw=read(HERE.parent/'broad_price_units_20261105_v1/normalization_plan.json')['adjustment_histories_as_published'];split_map={};blocked_map=defaultdict(set);native=defaultdict(list)
 for e in base['us_corporate_actions']:
  if e['symbol'] not in codes or e['kind']=='dividend':continue
  key=e['symbol'],e['date'];native[key].append(e)
  if e['kind']=='split':
   assert key not in split_map;split_map[key]=dict(symbol=e['symbol'],date=e['date'],ratio=float(e['ratio']),source=e['source'],basis='existing_native_pure_share_contract')
  else:blocked_map[key].add(source_label(e['source']))
 for symbol,events in raw.items():
  symbol=symbol+'.US'
  if symbol not in codes:continue
  for e in events:
   key=symbol,e['date'];ratio=e['numerator']/e['denominator']
   if key in native:continue
   if ratio>=2 and float(ratio).is_integer():split_map[key]=dict(symbol=symbol,date=e['date'],ratio=float(ratio),source=e['source'],basis='inherited_declared_integer_forward_research_model')
   else:blocked_map[key].add(source_label(e['source']))
 splits=[split_map[k] for k in sorted(split_map)];blocked=[dict(symbol=k[0],date=k[1],source='|'.join(sorted(v))) for k,v in sorted(blocked_map.items())]
 out=HERE/'runtime/inputs_full_history';out.mkdir();save(out/'unit_events.json',dict(pure_splits=splits,nonordinary=blocked,scope='Feature-unit research assumptions;not new legal-share or funded entitlement admission'))
 loaded=trend_monthly_inputs(nominal,splits,blocked);assert dates.isin(loaded['labels'].index).all()
 learned=lagged_trend_coefficients(loaded['features'],loaded['labels'],loaded['label_ends'],loaded['eligible'])
 loaded['labels'].to_csv(out/'training_price_returns.csv');loaded['label_ends'].to_csv(out/'training_label_ends.csv');loaded['eligible'].to_csv(out/'nominal_price_eligible.csv')
 loaded['nominal_month_close'].to_csv(out/'nominal_month_close.csv');loaded['split_unit_month_close'].to_csv(out/'split_unit_month_close.csv')
 learned['averaged_coefficients'].to_csv(out/'averaged_coefficients.csv');learned['fitted_coefficients'].to_csv(out/'fitted_coefficients.csv');save(out/'regression_records.json',learned['regressions']);save(out/'coefficient_clocks.json',learned['clocks'])
 inputs=dict(close=loaded['nominal_month_close'])
 for L in TREND_HORIZONS:
  loaded['features'][L].to_csv(out/(f'ma_{L}.csv'));loaded['observed_lengths'][L].to_csv(out/(f'length_{L}.csv'))
  inputs[f'trend_ma_{L}']=loaded['features'][L]
  inputs[f'trend_beta_{L}']=pd.DataFrame(np.repeat(learned['averaged_coefficients'][L].to_numpy()[:,None],len(codes),axis=1),index=inputs['close'].index,columns=codes)
 registry=Registry();forecast=registry.compute('core_equity_trend_forecast',inputs).where(loaded['eligible'])
 # Current target/eligibility must never determine the current forecast.
 pivot=pd.Timestamp('2024-12-31');altered_labels=loaded['labels'].copy();altered_labels.loc[pivot:]*=-37
 changed_features={k:v.copy() for k,v in loaded['features'].items()}
 for f in changed_features.values():f.loc[f.index>pivot]*=23
 altered_eligible=loaded['eligible'].copy();altered_eligible.loc[pivot:]=False
 changed=lagged_trend_coefficients(changed_features,altered_labels,loaded['label_ends'],altered_eligible)
 pd.testing.assert_frame_equal(learned['averaged_coefficients'].loc[:pivot],changed['averaged_coefficients'].loc[:pivot],check_exact=True)
 shorter=trend_monthly_inputs(nominal.loc[:pivot],splits,blocked);short_model=lagged_trend_coefficients(shorter['features'],shorter['labels'],shorter['label_ends'],shorter['eligible'])
 for L in TREND_HORIZONS:pd.testing.assert_frame_equal(loaded['features'][L].loc[:pivot],shorter['features'][L],check_exact=True)
 pd.testing.assert_frame_equal(learned['averaged_coefficients'].loc[:pivot],short_model['averaged_coefficients'],check_exact=True)
 forecast.to_csv(out/'all_monthly_forecasts.csv');source=forecast.reindex(dates).where(baseline.notna());coverage=baseline.where(source.notna());rank=baseline.rank(axis=1,pct=True)
 for day in dates:
  known=source.loc[day].dropna();assert len(known)>=2 and np.ptp(known.to_numpy())>1e-12,('Degenerate current forecast;no alphabetical fallback',str(day))
 blend=(.75*rank+.25*source.rank(axis=1,pct=True)).where(source.notna(),rank)
 policies=dict(baseline=baseline,trend_source=source,coverage_control=coverage,blend=blend)
 assert source.notna().equals(coverage.notna()) and blend.notna().equals(baseline.notna())
 for name,frame in policies.items():frame.to_csv(out/(name+'.csv'))
 equal=sum(loaded['features'].values())/len(TREND_HORIZONS);equal=equal.reindex(dates).where(source.notna())
 diagnostic_labels=HERE.parent/'multifactor_50_rd_20261111_v1/runtime/features/labels.csv';y=panel(diagnostic_labels).reindex(index=dates,columns=codes);receipts=[]
 for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
  folder=out/'diagnostics'/split;folder.mkdir(parents=True);target=y.reindex(subset);target.to_csv(folder/'returns.csv')
  for name,frame in {**policies,'equal_MA_diagnostic':equal}.items():
   file=folder/(name+'.csv');frame.reindex(subset).where(target.notna()).to_csv(file)
   result=json.loads(FactorAnalysisTool().execute(factor_csv=str(file),return_csv=str(folder/'returns.csv'),output_dir=str(folder/name),n_groups=5));assert result['status']=='ok',result
   receipts.append(dict(split=split,factor=name,result=result,factor_csv=str(file),return_csv=str(folder/'returns.csv')))
 save(out/'factor_receipts.json',receipts)
 # Alias names prevent accidental collision with the prior frozen insider blend.
 aliases={'trend_source':'trend_source','coverage_control':'trend_coverage_control','blend':'trend_blend'};entries=[]
 for old in bridge['sources']:
  entry=deepcopy(old);symbol=old['symbol'];dest=out/(symbol+'.csv');fields={f'score_monthly_{alias}':key for key,alias in aliases.items()}
  with open(old['path'],newline='') as a,dest.open('w',newline='') as b:
   reader=csv.DictReader(a);assert not(set(reader.fieldnames)&set(fields));writer=csv.DictWriter(b,fieldnames=reader.fieldnames+list(fields));writer.writeheader()
   for row in reader:
    day=pd.Timestamp(row[reader.fieldnames[0]])
    for field,key in fields.items():
     value=policies[key].at[day,symbol] if day in dates and symbol in codes else np.nan;row[field]=repr(float(value)) if pd.notna(value) else ''
    writer.writerow(row)
  with open(old['path'],newline='') as a,dest.open(newline='') as b:
   for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
  entry['path']=str(dest);entry['columns'].update({field:field for field in fields});entries.append(entry)
 (out/'data_bridge.yaml').write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False));shutil.copyfile(item['base_config'],out/'base_config.json')
 budget=pd.read_csv(item['budget_path'],float_precision='round_trip')
 for key in policies:budget[key]=budget.baseline
 budget.to_csv(out/'budget_schedule.csv',index=False)
 for field,name in [('bridge','data_bridge.yaml'),('base_config','base_config.json'),('budget_path','budget_schedule.csv')]:
  f=out/name;item[field]=str(f);item[{'bridge':'bridge_sha256','base_config':'base_config_sha256','budget_path':'budget_sha256'}[field]]=sha(f)
 item['input_hashes']={e['path']:sha(e['path']) for e in entries};item['score_policy']='baseline'
 verify=dict(full_warmup_source=True,funded_quote_overlap_cells=overlap_cells,max_funded_quote_overlap_relative_error=max_overlap_relative_error,raw_nominal_price_rows=int(nominal.notna().sum().sum()),monthly_rows=len(forecast),source_regression_months=sum(r['status']=='fitted' for r in learned['regressions']),source_admitted_by_decision={str(d.date()):int(n) for d,n in source.notna().sum(axis=1).items()},partial_MA1000_admitted_cells=int((loaded['observed_lengths'][1000].reindex(dates).lt(1000)&source.notna()).sum().sum()),all_current_forecasts_nonconstant=True,source_and_coverage_masks_exact=True,baseline_blend_finite_eligibility_exact=True,future_labels_features_and_eligibility_prefix_exact=True,truncated_source_history_prefix_exact=True,original_quote_and_previous_score_strings_preserved=True,all_budgets_unchanged=True,price_filter_nominal_ge5=True,price_training_excludes_ordinary_cash_dividends=True,CRSP_NYSE_decile_and_full_universe_replication=False,source_partial_history_disclosed=True,registry_target_independent=True)
 deps={**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes']}
 for p in [close_path,nominal_path,HERE/'warmup_admission.json',diagnostic_labels,out/'unit_events.json',out/'regression_records.json',out/'coefficient_clocks.json',out/'all_monthly_forecasts.csv']:deps[str(p)]=sha(p)
 save(out/'input_verification.json',verify);save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}));shutil.copyfile(HERE/'protocol.json',out/'protocol.json')
 save(HERE/'registry_metadata.json',registry.get('core_equity_trend_forecast').meta);save(HERE/'screen_summary.json',dict(calls=len(receipts),diagnostic_results=[dict(split=r['split'],factor=r['factor'],**r['result']) for r in receipts],input_verification=verify,goal_complete=False))
 print('PREPARED_NATIVE_TREND',len(forecast),'months,15native diagnostics;mineligible',min(verify['source_admitted_by_decision'].values()),flush=True)
if __name__=='__main__':main()
