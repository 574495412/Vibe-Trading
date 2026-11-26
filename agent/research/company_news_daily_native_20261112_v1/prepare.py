"""Native Registry features/diagnostics and unchanged-account source preparation."""
from copy import deepcopy
from pathlib import Path
import csv,json
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool

def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    assert sha(__file__)==read(HERE/'prepare_freeze.json')['prepare_sha256']
    protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for p,h in {**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes']}.items():assert sha(p)==h,p
    capture=read(HERE/'capture_completion.json');assert capture['status']=='terminal' and capture['attempts']==capture['expected']==42
    parent=HERE.parent/'us_risk_budget_price_return_native_20261111_v1';prior=read(parent/'runtime/inputs_recent/prepared.json');item=deepcopy(prior['markets']['US'])
    for p,h in item['input_hashes'].items():assert sha(p)==h,p
    for name in ['bridge','base_config','budget_path']:assert sha(item[name])==item[{'bridge':'bridge_sha256','base_config':'base_config_sha256','budget_path':'budget_sha256'}[name]]
    dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);close_path=HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv';close=panel(close_path).reindex(dates);codes=close.columns
    bridge=yaml.safe_load(Path(item['bridge']).read_text());baseline=pd.DataFrame(np.nan,index=dates,columns=codes)
    for entry in bridge['sources']:
        if entry['symbol'] in codes:baseline[entry['symbol']]=panel(entry['path'])['score_monthly_baseline'].reindex(dates)
    count=pd.DataFrame(np.nan,index=dates,columns=codes);total=count.copy();source_hashes={}
    aliases=pd.read_csv(HERE/'runtime/daily_inputs/frozen2022_aliases.csv',dtype=str)
    headers=read(HERE.parent/'industry_peer_native_20261111_v1/capture_headers_v1.json')
    identities={member+'.US':row for row in headers['rows'] for member in row['members']}
    for alias in aliases.itertuples():
        original=identities[alias.symbol];assert original['parsed']['filer_name']==alias.alias and original['available_at']==alias.known_at
        assert original['sha256']==alias.source_sha256==sha(original['path']);source_hashes[original['path']]=original['sha256']
    assert list(r['decision'] for r in capture['rows'])==[str(d.date()) for d in dates]
    for row in capture['rows']:
        assert pd.Timestamp(row['available_at'])<=pd.Timestamp(row['decision_close'])
        if row['status']!='ok':continue
        for name,key in [('archive_path','archive_sha256'),('feature_path','feature_sha256'),('selected_path','selected_sha256')]:assert sha(row[name])==row[key];source_hashes[row[name]]=row[key]
        values=pd.read_csv(row['feature_path'],index_col=0,float_precision='round_trip').reindex(codes);date=pd.Timestamp(row['decision'])
        count.loc[date]=values.nameset_count;total.loc[date]=values.nameset_tone_sum
    assert count.notna().any().any();out=HERE/'runtime/inputs_recent';out.mkdir()
    count.to_csv(out/'daily_nameset_count.csv');total.to_csv(out/'daily_nameset_tone_sum.csv')
    inputs=dict(close=close,daily_nameset_count=count,daily_nameset_tone_sum=total);reg=Registry();raw={};metadata={}
    for key,name in [('coverage',protocol['factor_ids'][0]),('tone',protocol['factor_ids'][1])]:
        metadata[name]=reg.get(name).meta;raw[key]=reg.compute(name,inputs).where(baseline.notna());raw[key].to_csv(out/('raw_'+key+'.csv'))
        pivot=dates[21];changed={k:v.copy() for k,v in inputs.items()};changed['daily_nameset_count'].loc[dates>pivot]+=777;changed['daily_nameset_tone_sum'].loc[dates>pivot]*=-9
        other=reg.compute(name,changed).where(baseline.notna());pd.testing.assert_frame_equal(raw[key].loc[:pivot],other.loc[:pivot],check_exact=True)
        truncated=reg.compute(name,{k:v.loc[:pivot] for k,v in inputs.items()}).where(baseline.loc[:pivot].notna());pd.testing.assert_frame_equal(raw[key].loc[:pivot],truncated,check_exact=True)
    save(HERE/'registry_metadata.json',metadata)
    rank=baseline.rank(axis=1,pct=True);coverage=raw['coverage'].rank(axis=1,pct=True).fillna(rank);tone=raw['tone'].rank(axis=1,pct=True).fillna(rank);rules=protocol['daily_parameters']
    scores=dict(baseline=baseline,coverage=rules['baseline_weight']*rank+rules['single_factor_weight']*coverage,tone=rules['baseline_weight']*rank+rules['single_factor_weight']*tone,mixed=rules['baseline_weight']*rank+rules['mixed_factor_weights'][0]*coverage+rules['mixed_factor_weights'][1]*tone)
    for key in scores:
        scores[key]=scores[key].where(baseline.notna());assert scores[key].notna().equals(baseline.notna());scores[key].to_csv(out/(key+'.csv'))
    diagnostics=HERE.parent/'equity_residual_volatility_native_20261111_v1/runtime/inputs_v4/US/diagnostics/all';labels_path=diagnostics/'returns.csv';labels=panel(labels_path)
    assert labels.index.equals(dates) and labels.columns.equals(codes)
    receipts=[]
    for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
        folder=out/'diagnostics'/split;folder.mkdir(parents=True);y=labels.reindex(subset);y.to_csv(folder/'returns.csv')
        for key,f in {**{'raw_'+k:v for k,v in raw.items()},**scores}.items():
            file=folder/(key+'.csv');f.reindex(subset).where(y.notna()).to_csv(file)
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(file),return_csv=str(folder/'returns.csv'),output_dir=str(folder/key),n_groups=5));assert result['status']=='ok',result
            receipts.append(dict(split=split,factor=key,result=result,factor_csv=str(file),return_csv=str(folder/'returns.csv')))
    assert len(receipts)==18;save(out/'factor_receipts.json',receipts)
    corr=[]
    for key,f in raw.items():
        for other in ['momentum','acceleration','filing']:
            values=f.corrwith(panel(diagnostics/('raw_'+other+'.csv')).reindex_like(f),axis=1,method='spearman').dropna()
            corr.append(dict(factor=key,other=other,valid_cross_sections=len(values),mean=float(values.mean()) if len(values) else None,near_duplicate_cross_sections=int(values.abs().gt(.99).sum())))
    save(out/'correlations.json',corr)
    budget=pd.read_csv(item['budget_path'],float_precision='round_trip')
    for key in scores:budget[key]=budget.adaptive
    budget.to_csv(out/'budget_schedule.csv',index=False)
    additions=['coverage','tone','mixed'];entries=[]
    for old in bridge['sources']:
        entry=deepcopy(old);symbol=old['symbol'];target=out/(symbol+'.csv')
        with open(old['path'],newline='') as source,target.open('w',newline='') as sink:
            reader=csv.DictReader(source);writer=csv.DictWriter(sink,fieldnames=reader.fieldnames+['score_monthly_'+k for k in additions]);writer.writeheader()
            for row in reader:
                date=pd.Timestamp(row[reader.fieldnames[0]])
                for key in additions:
                    value=scores[key].at[date,symbol] if date in dates and symbol in codes else np.nan;row['score_monthly_'+key]=repr(float(value)) if pd.notna(value) else ''
                writer.writerow(row)
        with open(old['path'],newline='') as a,target.open(newline='') as b:
            for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
        entry['path']=str(target);entry['columns'].update({f'score_monthly_{k}':f'score_monthly_{k}' for k in additions});entries.append(entry)
    target_bridge=out/'data_bridge.yaml';target_bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False));(out/'base_config.json').write_bytes(Path(item['base_config']).read_bytes())
    item.update(bridge=str(target_bridge),bridge_sha256=sha(target_bridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),input_hashes={e['path']:sha(e['path']) for e in entries},score_policy='baseline',prior_run=read(parent/'results.json')['primary']['run_dir'])
    verification=dict(expected_source_days=42,accepted_source_days=capture['successful'],unknown_source_days=[dict(decision=r['decision'],day=r['source_day'],error=r.get('error')) for r in capture['rows'] if r['status']!='ok'],stock_eligibility_unchanged=True,all_adaptive_budgets_unchanged=True,original_quote_strings_preserved=True,all_source_availability_no_later_than_decision=True,future_input_values_perturbed_prefix_invariant=True,truncated_inputs_prefix_invariant=True,full_text_semantic_relevance_certified=False,historical_first_seen_certified=False,source_counts_and_tone_known_cells=int(count.notna().sum().sum()))
    save(out/'timing_verification.json',verification)
    deps={**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes'],**source_hashes};deps.update({str(p):sha(p) for p in [Path(__file__),HERE/'capture_completion.json',HERE/'daily_source_plan.json',labels_path,close_path,out/'daily_nameset_count.csv',out/'daily_nameset_tone_sum.csv',out/'budget_schedule.csv',out/'timing_verification.json']})
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes());save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}))
    save(HERE/'screen_summary.json',dict(calls=18,diagnostic_results=[dict(split=r['split'],factor=r['factor'],**r['result']) for r in receipts],correlations=corr,source_admission=verification,claim='Local literal-name source-characteristic falsification,not economic issuer sentiment or paper replication',goal_complete=False))
    print('PREPARED_DAILY_NEWS',capture['successful'],'source days;18native diagnostics',flush=True)

if __name__=='__main__':main()
