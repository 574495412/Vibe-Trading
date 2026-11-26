"""Prepare macro response features through native window admission and Registry.
No funded-account simulation. Existing execution quotes remain byte-string equal.
"""
from copy import deepcopy
from pathlib import Path
import csv
import json
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha
from backtest.loaders.macro_response_windows import admitted_macro_response_windows,prepared_response_endpoints
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for p,h in {**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes']}.items():assert sha(p)==h,p
    parent=HERE.parent/'us_risk_budget_price_return_native_20261111_v1';original=read(parent/'runtime/inputs_recent/prepared.json');item=deepcopy(original['markets']['US'])
    for p,h in item['input_hashes'].items():assert sha(p)==h,p
    assert sha(item['bridge'])==item['bridge_sha256'] and sha(item['base_config'])==item['base_config_sha256'] and sha(item['budget_path'])==item['budget_sha256']
    dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);rules=protocol['response_parameters']
    assert len(dates)==42
    bls_path=HERE.parent/'bls_macro_state_repair_native_20261112_v1/runtime/inputs_recent/original_release_values.csv'
    fed_path=HERE.parent/'macro_news_native_20261112_v1/runtime/inputs_recent/events.csv'
    bls=pd.read_csv(bls_path);fed=pd.read_csv(fed_path);assert len(bls)==168 and len(fed)==30
    # CPI headline/core are two values from ONE publication, not two events.
    for _,group in bls.groupby('source_url'):
        assert all(group[k].nunique()==1 for k in ['published_at','available_at','content_sha256'])
    publications=bls.drop_duplicates('source_url');assert len(publications)==112
    events=pd.concat([pd.DataFrame([dict(event_id='BLS:'+r.source_url.rsplit('/',1)[-1],event_type='employment' if r.series_id=='UNRATE' else 'inflation',published_at=r.published_at,available_at=r.available_at,source_url=r.source_url,content_sha256=r.content_sha256) for r in publications.itertuples()]),fed[['event_id','event_type','published_at','available_at','source_url','content_sha256']]],ignore_index=True)
    assert len(events)==142 and not events.event_id.duplicated().any()
    close_path=HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv';close=panel(close_path);codes=close.columns
    market_path=HERE.parent/'source_strategy_rd_20261106_v1/inputs/SPY.US.csv';market=panel(market_path)['total_return'].reindex(close.index)
    bridge=yaml.safe_load(Path(item['bridge']).read_text());baseline=pd.DataFrame(np.nan,index=dates,columns=codes)
    for entry in bridge['sources']:
        if entry['symbol'] in codes:baseline[entry['symbol']]=panel(entry['path'])['score_monthly_baseline'].reindex(dates)
    assert len(codes)==495 and len(bridge['sources'])==503
    selected=admitted_macro_response_windows(events,close.index,dates,reaction_closes=rules['reaction_closes'],max_age_days=rules['maximum_event_age_calendar_days'])
    windows={'macro':selected['chosen']}
    for key,lag in [('recent',0),('lagged',rules['lagged_control_end_lag_sessions'])]:
        windows[key]=[]
        for day in dates:
            last=close.index.get_loc(day)-lag;first=last-rules['reaction_closes']+1;assert first>=0
            windows[key].append(dict(decision=str(day.date()),sessions=[str(d.date()) for d in close.index[first:last+1]]))
    events_mask=pd.DataFrame(False,index=close.index,columns=codes)
    for action in read(item['base_config'])['us_corporate_actions']:
        assert action['kind'] not in {'dividend','cash_dividend'}
        if action['symbol'] in codes and pd.Timestamp(action['date']) in close.index:events_mask.at[pd.Timestamp(action['date']),action['symbol']]=True
    out=HERE/'runtime/inputs_recent';out.mkdir(parents=True,exist_ok=False)
    events.to_csv(out/'source_events.csv',index=False);save(out/'window_manifest.json',dict(macro=selected,controls={k:v for k,v in windows.items() if k!='macro'}))
    registry=Registry();name=protocol['factor_ids'][0];save(HERE/'registry_metadata.json',{name:registry.get(name).meta})
    raw={};coverage={};endpoint_hashes={}
    for key,manifest in windows.items():
        inputs=prepared_response_endpoints(close,market,dates,manifest,event_mask=events_mask)
        raw[key]=registry.compute(name,inputs['panel']).where(baseline.notna());coverage[key]=inputs['coverage']
        raw[key].to_csv(out/('raw_'+key+'.csv'))
        # Prices after the 22nd decision cannot influence any earlier input.
        pivot=dates[21];changed_close=close.copy();changed_market=market.copy();changed_close.loc[close.index>pivot]*=9;changed_market.loc[market.index>pivot]*=3
        prefix=[w for w in manifest if pd.Timestamp(w['decision'])<=pivot]
        changed=prepared_response_endpoints(changed_close,changed_market,dates[:22],prefix,event_mask=events_mask)
        result=registry.compute(name,changed['panel']).where(baseline.reindex(dates[:22]).notna())
        pd.testing.assert_frame_equal(raw[key].loc[:pivot],result,check_exact=True)
        truncated=prepared_response_endpoints(close.loc[:pivot],market.loc[:pivot],dates[:22],prefix,event_mask=events_mask.loc[:pivot])
        for k in truncated['panel']:pd.testing.assert_frame_equal(changed['panel'][k],truncated['panel'][k],check_exact=True)
    cutoff=pd.Timestamp(selected['chosen'][21]['decision_close'])
    future=pd.to_datetime(events.available_at,utc=True)>cutoff
    changed_events=events.copy();changed_events.loc[future,'event_type']='PERTURBED_FUTURE'
    shortened=admitted_macro_response_windows(events.loc[~future],close.index,dates[:22],reaction_closes=rules['reaction_closes'],max_age_days=rules['maximum_event_age_calendar_days'])
    changed=admitted_macro_response_windows(changed_events,close.index,dates[:22],reaction_closes=rules['reaction_closes'],max_age_days=rules['maximum_event_age_calendar_days'])
    expected=[w for w in selected['chosen'] if pd.Timestamp(w['decision'])<=dates[21]]
    assert expected==changed['chosen']==shortened['chosen']
    base_rank=baseline.rank(axis=1,pct=True);scores={'baseline':baseline}
    for policy,key in [('macro_response','macro'),('recent_control','recent'),('lagged_control','lagged')]:
        rank=raw[key].rank(axis=1,pct=True)
        scores[policy]=(rules['baseline_weight']*base_rank+rules['response_weight']*rank).where(rank.notna(),base_rank).where(baseline.notna())
        assert scores[policy].notna().equals(baseline.notna())
    for key,frame in scores.items():frame.to_csv(out/(key+'.csv'))
    for key,frame in raw.items():coverage[key+'_eligible']=[dict(decision=str(day.date()),eligible_baseline=int(baseline.loc[day].notna().sum()),known=int(frame.loc[day].notna().sum())) for day in dates]
    save(out/'coverage.json',coverage)
    comparisons={**raw}
    old_diag=HERE.parent/'equity_residual_volatility_native_20261111_v1/runtime/inputs_v4/US/diagnostics/all'
    for key in ['momentum','acceleration','filing']:comparisons[key]=panel(old_diag/('raw_'+key+'.csv')).reindex(index=dates,columns=codes)
    correlations=[]
    for key,other in comparisons.items():
        if key=='macro':continue
        for method in ['pearson','spearman']:
            values=raw['macro'].corrwith(other,axis=1,method=method);finite=values.dropna()
            correlations.append(dict(other=key,method=method,valid_cross_sections=len(finite),mean=float(finite.mean()),median=float(finite.median()),near_duplicate_cross_sections=int(finite.abs().gt(.99).sum())))
    save(out/'correlations.json',correlations)
    budget=pd.read_csv(item['budget_path'],float_precision='round_trip')
    for key in scores:budget[key]=budget['adaptive']
    budget.to_csv(out/'budget_schedule.csv',index=False)
    labels_path=old_diag/'returns.csv';labels=panel(labels_path);assert labels.index.equals(dates) and labels.columns.equals(codes)
    receipts=[]
    for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
        folder=out/'diagnostics'/split;folder.mkdir(parents=True);y=labels.reindex(subset);y.to_csv(folder/'returns.csv')
        for key,frame in {**{'raw_'+k:v for k,v in raw.items()},**scores}.items():
            factor=folder/(key+'.csv');frame.reindex(subset).where(y.notna()).to_csv(factor)
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(factor),return_csv=str(folder/'returns.csv'),output_dir=str(folder/key),n_groups=5))
            assert result['status']=='ok',result
            receipts.append(dict(split=split,factor=key,result=result,factor_csv=str(factor),return_csv=str(folder/'returns.csv')))
    assert len(receipts)==21;save(out/'factor_receipts.json',receipts)
    entries=[];additions=['macro_response','recent_control','lagged_control']
    for old in bridge['sources']:
        entry=deepcopy(old);symbol=old['symbol'];path=out/(symbol+'.csv')
        with open(old['path'],newline='') as source,path.open('w',newline='') as target:
            reader=csv.DictReader(source);writer=csv.DictWriter(target,fieldnames=reader.fieldnames+['score_monthly_'+k for k in additions]);writer.writeheader()
            for row in reader:
                date=pd.Timestamp(row[reader.fieldnames[0]])
                for key in additions:
                    value=scores[key].at[date,symbol] if date in dates and symbol in codes else np.nan
                    row['score_monthly_'+key]=repr(float(value)) if pd.notna(value) else ''
                writer.writerow(row)
        with open(old['path'],newline='') as a,path.open(newline='') as b:
            for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
        entry['path']=str(path);entry['columns'].update({f'score_monthly_{k}':f'score_monthly_{k}' for k in additions});entries.append(entry)
    target_bridge=out/'data_bridge.yaml';target_bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False));(out/'base_config.json').write_bytes(Path(item['base_config']).read_bytes())
    save(out/'timing_verification.json',dict(source_publications=142,unique_bls_publications=112,unique_fomc_publications=30,decisions=len(dates),decisions_with_selected_macro_window=len(selected['chosen']),future_event_metadata_and_history_prefix_invariant=True,future_prices_perturbed_and_history_truncated_prefix_invariant=True,original_quote_strings_preserved=True,stock_eligibility_unchanged=True,all_adaptive_budgets_unchanged=True,historical_first_seen_certified=False,company_news_history_admitted=False))
    item.update(bridge=str(target_bridge),bridge_sha256=sha(target_bridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),input_hashes={e['path']:sha(e['path']) for e in entries},budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),score_policy='baseline',prior_run=read(parent/'results.json')['primary']['run_dir'])
    deps={**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes']}
    deps.update({str(p):sha(p) for p in [market_path,labels_path,out/'source_events.csv',out/'window_manifest.json',out/'coverage.json',out/'correlations.json',out/'budget_schedule.csv',out/'timing_verification.json']})
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes());save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}))
    save(HERE/'screen_summary.json',dict(calls=len(receipts),diagnostic_results=[dict(split=r['split'],factor=r['factor'],**r['result']) for r in receipts],correlations=correlations,new_mathematical_factor_claim=False,goal_complete=False))
    print('PREPARED_MACRO_RESPONSE',len(selected['chosen']),'decisions;',len(receipts),'native diagnostics',flush=True)

if __name__=='__main__':main()
