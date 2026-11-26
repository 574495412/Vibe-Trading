"""Registry source factor/native explicit combination/diagnostics;no accounts."""
from copy import deepcopy
from collections import Counter
from functools import lru_cache
from pathlib import Path
from statistics import mean,stdev
import csv
import json
import math
import shutil

import numpy as np
import pandas as pd
import yaml

from common import HERE,ROOT,read,save,sha
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')


def scalar_column(values):
    @lru_cache(None)
    def growth(i):return values[i]-values[i-12] if i>=12 and math.isfinite(values[i]) and math.isfinite(values[i-12]) else None
    @lru_cache(None)
    def innovation(i):
        g=growth(i)
        if g is None:return None
        past=[growth(i-3*j) for j in range(1,9) if i>=3*j];past=[v for v in past if v is not None]
        return g-mean(past) if past else None
    output=[]
    for i in range(len(values)):
        current=innovation(i);past=[innovation(i-3*j) for j in range(1,9) if i>=3*j];past=[v for v in past if v is not None]
        sd=stdev(past) if len(past)>1 else None
        value=current/sd if current is not None and sd is not None and sd>1e-8 else None
        output.append((value,len(past)))
    return output


def main():
    protocol=read(HERE/'protocol.json')
    for p,h in protocol['inputs'].items():assert sha(p)==h,p
    receipt=read(HERE/'snapshot_receipt.json')
    for p,h in {**receipt['sources'],**receipt['files']}.items():assert sha(p)==h,p
    out=HERE/'runtime/inputs_recent';out.mkdir(exist_ok=False)
    parent=HERE.parent/'fomc_text_response_native_20261112_v1/runtime/inputs_recent'
    item=deepcopy(read(parent/'prepared.json')['markets']['US'])
    for p,h in item['input_hashes'].items():assert sha(p)==h,p
    for p,k in [('bridge','bridge_sha256'),('base_config','base_config_sha256'),('budget_path','budget_sha256')]:assert sha(item[p])==item[k]
    values=panel(HERE/'runtime/snapshots/revenue_per_share.csv');allowed=panel(HERE/'runtime/snapshots/unit_admission.csv').astype(bool)
    registry=Registry();raw=registry.compute('core_sec_drift_revenue_surprise',{'fund:quarter_revenue_per_basic_share':values})
    dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);codes=values.columns
    checked=0;history_counts=Counter();max_error=0.
    for symbol in codes:
        for i,(expected,n) in enumerate(scalar_column(values[symbol].to_list())):
            actual=raw.iloc[i][symbol]
            if expected is None:assert pd.isna(actual)
            else:
                assert math.isclose(actual,expected,rel_tol=1e-9,abs_tol=1e-10),(symbol,i,actual,expected)
                max_error=max(max_error,abs(actual-expected));checked+=1
            if values.index[i] in dates and pd.notna(actual):history_counts[n]+=1
    pivot=pd.Timestamp('2024-12-31');changed=values.copy();changed.loc[values.index>pivot]*=-17
    pd.testing.assert_frame_equal(raw.loc[:pivot],registry.compute('core_sec_drift_revenue_surprise',{'fund:quarter_revenue_per_basic_share':changed}).loc[:pivot],check_exact=True)
    pd.testing.assert_frame_equal(raw.loc[:pivot],registry.compute('core_sec_drift_revenue_surprise',{'fund:quarter_revenue_per_basic_share':values.loc[:pivot]}),check_exact=True)
    bridge=yaml.safe_load(Path(item['bridge']).read_text())
    baseline=pd.DataFrame({e['symbol']:panel(e['path']).score_monthly_baseline.reindex(dates) for e in bridge['sources']}).reindex(columns=codes)
    source=raw.reindex(dates).where(allowed.reindex(dates)&baseline.notna());coverage=baseline.where(source.notna())
    ranks=dict(baseline=baseline.rank(axis=1,pct=True),revenue=source.rank(axis=1,pct=True))
    result=combine_factors(ranks,method='explicit',weights=dict(baseline=.75,revenue=.25),standardize=False)
    blend=result.composite.where(source.notna(),ranks['baseline']).where(baseline.notna());result.weights.to_csv(out/'native_combination_weights.csv')
    assert source.notna().equals(coverage.notna()) and blend.notna().equals(baseline.notna())
    for date in dates:
        known=source.loc[date].dropna();assert len(known)>=10 and np.ptp(known.to_numpy())>1e-12
    raw.to_csv(out/'all_raw_revenue_surprise.csv')
    scores=dict(baseline=baseline,revenue_source=source,coverage_control=coverage,blend=blend)
    for name,frame in scores.items():frame.to_csv(out/(name+'.csv'))
    labels=panel(parent/'diagnostics/all/returns.csv').reindex(index=dates,columns=codes);receipts=[]
    for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
        folder=out/'diagnostics'/split;folder.mkdir(parents=True);labels.reindex(subset).to_csv(folder/'returns.csv')
        for name,frame in scores.items():
            file=folder/(name+'.csv');frame.reindex(subset).where(labels.reindex(subset).notna()).to_csv(file)
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(file),return_csv=str(folder/'returns.csv'),output_dir=str(folder/name),n_groups=5));assert result['status']=='ok',result
            receipts.append(dict(split=split,factor=name,result=result))
    save(out/'factor_receipts.json',receipts)
    aliases=dict(revenue_source='revenue_surprise',coverage_control='revenue_coverage',blend='revenue_blend');entries=[]
    for old in bridge['sources']:
        new=deepcopy(old);symbol=old['symbol'];dest=out/(symbol+'.csv');fields=['score_monthly_'+alias for alias in aliases.values()]
        with open(old['path'],newline='') as a,dest.open('w',newline='') as b:
            reader=csv.DictReader(a);assert not set(fields)&set(reader.fieldnames);writer=csv.DictWriter(b,fieldnames=reader.fieldnames+fields);writer.writeheader()
            for row in reader:
                day=pd.Timestamp(row[reader.fieldnames[0]])
                for name,alias in aliases.items():
                    value=scores[name].at[day,symbol] if day in dates and symbol in codes else np.nan;row['score_monthly_'+alias]=repr(float(value)) if pd.notna(value) else ''
                writer.writerow(row)
        with open(old['path'],newline='') as a,dest.open(newline='') as b:
            for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
        new['path']=str(dest);new['columns'].update({f:f for f in fields});entries.append(new)
    (out/'data_bridge.yaml').write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False));shutil.copyfile(item['base_config'],out/'base_config.json')
    budget=pd.read_csv(item['budget_path'],float_precision='round_trip')
    for key in scores:budget[key]=budget.baseline
    budget.to_csv(out/'budget_schedule.csv',index=False)
    for field,name,key in [('bridge','data_bridge.yaml','bridge_sha256'),('base_config','base_config.json','base_config_sha256'),('budget_path','budget_schedule.csv','budget_sha256')]:item[field]=str(out/name);item[key]=sha(out/name)
    item['input_hashes']={e['path']:sha(e['path']) for e in entries};item['score_policy']='baseline'
    deps={**protocol['inputs'],**receipt['sources'],**receipt['files']}
    for p in [HERE/'prepare.py',ROOT/'agent/backtest/loaders/sec_quarterly_revenue.py',ROOT/'agent/src/quantlib/revenue_surprise.py',ROOT/'agent/src/factors/zoo/core/sec_drift_revenue_surprise.py',ROOT/'agent/src/quantlib/combination.py']:deps[str(p)]=sha(p)
    save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}));shutil.copyfile(HERE/'protocol.json',out/'protocol.json')
    verify=dict(native_factor_analysis_calls=len(receipts),scalar_factor_states_checked=checked,max_absolute_scalar_error=max_error,prior_innovation_counts=dict(history_counts),known_by_decision={str(d.date()):int(source.loc[d].notna().sum()) for d in dates},source_coverage_masks_exact=True,baseline_blend_masks_exact=True,future_input_and_truncation_prefix_exact=True,all_previous_quote_strings_and_fields_preserved=True,all_adaptive_budgets_unchanged=True,native_explicit_combination=True,goal_complete=False)
    save(HERE/'screen_summary.json',verify);save(HERE/'registry_metadata.json',registry.get('core_sec_drift_revenue_surprise').meta)
    print('PREPARED_REVENUE_SURPRISE',checked,'scalar states;',len(receipts),'native diagnostics;mincoverage',min(verify['known_by_decision'].values()),flush=True)


if __name__=='__main__':main()
