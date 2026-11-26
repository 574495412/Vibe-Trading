"""Complete native monthly input admission,Registry features and diagnostics."""
from copy import deepcopy
from pathlib import Path
import csv,json
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha
from backtest.loaders.monthly_share_volume import monthly_share_volume_inputs
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool

def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for p,h in {**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes']}.items():assert sha(p)==h,p
    parent=HERE.parent/'us_risk_budget_price_return_native_20261111_v1';old=read(parent/'runtime/inputs_recent/prepared.json');item=deepcopy(old['markets']['US'])
    for p,h in item['input_hashes'].items():assert sha(p)==h,p
    for key in ['bridge','base_config','budget_path']:assert sha(item[key])==item[{'bridge':'bridge_sha256','base_config':'base_config_sha256','budget_path':'budget_sha256'}[key]]
    price_path=HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv';close=panel(price_path);codes=close.columns;dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions'])
    volume_receipt=read(HERE.parent/'github_candidates_data_20261110_v2/restored_volume.json');volume_path=Path(volume_receipt['panel']);assert sha(volume_path)==volume_receipt['panel_sha256'];volume=panel(volume_path).reindex(index=close.index,columns=codes)
    bridge=yaml.safe_load(Path(item['bridge']).read_text());baseline=pd.DataFrame(np.nan,index=dates,columns=codes)
    for entry in bridge['sources']:
        if entry['symbol'] in codes:baseline[entry['symbol']]=panel(entry['path'])['score_monthly_baseline'].reindex(dates)
    assert len(codes)==495 and len(dates)==42 and len(bridge['sources'])==503
    native=monthly_share_volume_inputs(close,volume,dates,baseline.notna());inputs=native['panel'];out=HERE/'runtime/inputs_recent';out.mkdir()
    native['monthly_close'].to_csv(out/'monthly_close.csv');native['monthly_share_volume'].to_csv(out/'monthly_share_volume.csv');save(out/'monthly_coverage.json',native['coverage'])
    for key,value in inputs.items():value.to_csv(out/(key+'.csv'))
    reg=Registry();raw={};meta={}
    for key,name in [('highvol',protocol['factor_ids'][0]),('momentum',protocol['factor_ids'][1])]:meta[name]=reg.get(name).meta;raw[key]=reg.compute(name,inputs).where(baseline.notna());raw[key].to_csv(out/('raw_'+key+'.csv'))
    save(HERE/'registry_metadata.json',meta)
    pivot=dates[21];changed_close=close.copy();changed_volume=volume.copy();changed_close.loc[close.index>pivot]*=7;changed_volume.loc[volume.index>pivot]*=11
    changed=monthly_share_volume_inputs(changed_close,changed_volume,dates,baseline.notna())['panel'];short=monthly_share_volume_inputs(close.loc[:pivot],volume.loc[:pivot],dates[:22],baseline.notna().iloc[:22])['panel']
    for key in inputs:
        pd.testing.assert_frame_equal(inputs[key].loc[:pivot],changed[key].loc[:pivot],check_exact=True);pd.testing.assert_frame_equal(inputs[key].loc[:pivot],short[key],check_exact=True)
    # Scalar oracle uses the six admitted calendar month endpoints and monthly
    # sums;it never calculates hypothetical targets,trades or account returns.
    checked=0
    for day in dates:
        month=day.to_period('M');row=native['monthly_close'];shares=native['monthly_share_volume'];periods=pd.period_range(month-6,month-1,freq='M')
        for symbol in codes:
            values=row.reindex(periods)[symbol]
            if np.isfinite(values).all() and values.gt(0).all():
                scalar=float(np.prod([values.iloc[i]/values.iloc[i-1] for i in range(1,6)])-1)
                vector=inputs['lagged_month_close'].at[day,symbol]/inputs['lagged_six_month_close'].at[day,symbol]-1
                assert abs(scalar-vector)<1e-12;checked+=1
    base_rank=baseline.rank(axis=1,pct=True);source_rank=raw['highvol'].rank(axis=1,pct=True).fillna(base_rank);rules=protocol['momvol_parameters']
    blend=(rules['baseline_weight']*base_rank+rules['source_weight']*source_rank).where(baseline.notna());assert blend.notna().equals(baseline.notna())
    scores=dict(baseline=baseline,blend=blend,source_highvol=raw['highvol'],mom_control=raw['momentum'])
    for key,frame in scores.items():frame.to_csv(out/(key+'.csv'))
    save(out/'signal_eligibility.json',[dict(decision=str(day.date()),**{key:int(frame.loc[day].notna().sum()) for key,frame in scores.items()}) for day in dates])
    diag=HERE.parent/'equity_residual_volatility_native_20261111_v1/runtime/inputs_v4/US/diagnostics/all';label_path=diag/'returns.csv';labels=panel(label_path);assert labels.index.equals(dates) and labels.columns.equals(codes)
    receipts=[]
    for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
        folder=out/'diagnostics'/split;folder.mkdir(parents=True);y=labels.reindex(subset);y.to_csv(folder/'returns.csv')
        for key,frame in {**{'raw_'+k:v for k,v in raw.items()},**scores}.items():
            file=folder/(key+'.csv');frame.reindex(subset).where(y.notna()).to_csv(file)
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(file),return_csv=str(folder/'returns.csv'),output_dir=str(folder/key),n_groups=5));assert result['status']=='ok',result
            receipts.append(dict(split=split,factor=key,result=result,factor_csv=str(file),return_csv=str(folder/'returns.csv')))
    assert len(receipts)==18;save(out/'factor_receipts.json',receipts)
    correlations=[]
    for key,frame in raw.items():
        for other in ['momentum','acceleration','filing']:
            value=frame.corrwith(panel(diag/('raw_'+other+'.csv')).reindex_like(frame),axis=1,method='spearman').dropna();correlations.append(dict(factor=key,other=other,cross_sections=len(value),mean=float(value.mean()) if len(value) else None,near_duplicate_cross_sections=int(value.abs().gt(.99).sum())))
    save(out/'correlations.json',correlations)
    budget=pd.read_csv(item['budget_path'],float_precision='round_trip')
    for key in scores:budget[key]=budget.adaptive
    budget.to_csv(out/'budget_schedule.csv',index=False)
    additions=['blend','source_highvol','mom_control'];entries=[]
    for old in bridge['sources']:
        entry=deepcopy(old);symbol=old['symbol'];target=out/(symbol+'.csv')
        with open(old['path'],newline='') as source,target.open('w',newline='') as sink:
            reader=csv.DictReader(source);writer=csv.DictWriter(sink,fieldnames=reader.fieldnames+['score_monthly_'+k for k in additions]);writer.writeheader()
            for row in reader:
                day=pd.Timestamp(row[reader.fieldnames[0]])
                for key in additions:
                    value=scores[key].at[day,symbol] if day in dates and symbol in codes else np.nan;row['score_monthly_'+key]=repr(float(value)) if pd.notna(value) else ''
                writer.writerow(row)
        with open(old['path'],newline='') as a,target.open(newline='') as b:
            for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
        entry['path']=str(target);entry['columns'].update({f'score_monthly_{k}':f'score_monthly_{k}' for k in additions});entries.append(entry)
    target_bridge=out/'data_bridge.yaml';target_bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False));(out/'base_config.json').write_bytes(Path(item['base_config']).read_bytes())
    item.update(bridge=str(target_bridge),bridge_sha256=sha(target_bridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),input_hashes={e['path']:sha(e['path']) for e in entries},score_policy='baseline',prior_run=read(parent/'results.json')['primary']['run_dir'])
    verification=dict(complete_exchange_calendar=True,calendar_months_not_compressed=True,missing_returns_not_filled=True,future_prices_and_volumes_prefix_invariant=True,truncated_history_prefix_invariant=True,scalar_five_month_return_checks=checked,source_and_baseline_asof_universe=True,baseline_and_blend_eligibility_unchanged=True,direct_source_score_eligibility_explicit=True,all_original_quote_strings_preserved=True,adaptive_budgets_unchanged=True,raw_share_volume_not_turnover=True,strict_complete_observed_month_warmup=24,source_tape_or_capacity_certified=False)
    save(out/'timing_verification.json',verification)
    deps={**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes']};deps.update({str(p):sha(p) for p in [Path(__file__),label_path,out/'monthly_close.csv',out/'monthly_share_volume.csv',out/'budget_schedule.csv',out/'timing_verification.json']})
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes());save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}))
    save(HERE/'screen_summary.json',dict(calls=18,diagnostic_results=[dict(split=r['split'],factor=r['factor'],**r['result']) for r in receipts],correlations=correlations,input_verification=verification,new_factor_replication_claim=False,goal_complete=False))
    print('PREPARED_MOMVOL',checked,'scalar checks;18native diagnostics',flush=True)

if __name__=='__main__':main()
