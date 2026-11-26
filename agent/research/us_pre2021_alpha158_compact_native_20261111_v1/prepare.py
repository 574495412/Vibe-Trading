"""Prepare causal trained weights and native diagnostics; preserve quote cells."""
from pathlib import Path
from copy import deepcopy
import csv
import json
import numpy as np
import pandas as pd
import yaml
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
from common import HERE,read,save,sha
from learner import forecast, ALPHA158
from alpha_inputs import build


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    protocol=read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    amended=None
    for name,v in protocol['inputs'].items():
        expected=amended['current_learner_sha256'] if name=='learner' and amended else v['sha256']
        assert sha(v['path'])==expected,v['path']
    registry=Registry();save(HERE/'registry_metadata.json',{f:registry.get(f).meta for f in protocol['factor_ids']})
    staged={};all_raw={name:[] for name in ['momentum','acceleration','filing']+ALPHA158};all_full=[];all_labels=[];all_ends=[]
    for cohort,rules in protocol['cohorts'].items():
        source=Path(protocol['inputs'][rules['prepared_input']]['path']);original=read(source)
        item=deepcopy(original['markets']['US'])
        for p,h in original['source_and_input_hashes'].items():assert sha(p)==h,p
        for p,h in item['input_hashes'].items():assert sha(p)==h,p
        dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions'])
        root=Path(protocol['panel_directories'][cohort+'_panels'])
        raw={name:panel(root/('raw_'+name+'.csv')) for name in ['momentum','acceleration','filing']}
        labels=panel(root/'diagnostics/all/returns.csv');codes=labels.columns
        full=pd.DataFrame(np.nan,index=dates,columns=codes)
        bridge=yaml.safe_load(Path(item['bridge']).read_text())
        for entry in bridge['sources']:
            if entry['symbol'] in codes:full[entry['symbol']]=panel(entry['path'])['score_monthly_combined'].reindex(dates)
        assert len(codes)==505 and labels.index.equals(dates)
        ends=pd.Series(list(dates[1:])+[pd.Timestamp(rules['end'])],index=dates)
        extra,feature_deps=build(cohort,dates,codes,full.notna(),protocol)
        raw.update(extra)
        staged[cohort]=dict(feature_deps=feature_deps,source=source,original=original,item=item,dates=dates,root=root,bridge=bridge,full=full,labels=labels)
        for name in all_raw:
            pd.testing.assert_index_equal(raw[name].index,dates,check_names=False)
            all_raw[name].append(raw[name].reindex(columns=codes))
        all_full.append(full);all_labels.append(labels);all_ends.append(ends)
    full=pd.concat(all_full);labels=pd.concat(all_labels);ends=pd.concat(all_ends)
    raw={name:pd.concat(values).reindex(index=full.index,columns=full.columns) for name,values in all_raw.items()}
    model=protocol['model'];kwargs=dict(window=model['training_window_months'],min_months=model['min_matured_months'],alpha=model['alpha'])
    predicted=forecast(raw,full,labels,ends,**kwargs)
    # An unfinished label may start before the pivot. Perturb by its *end*,
    # not its observation date, to audit the mature-label embargo itself.
    pivot=full.index[len(full)//2];altered=labels.copy();altered.loc[ends>pivot]*=-13
    changed_raw={name:frame.copy() for name,frame in raw.items()}
    for frame in changed_raw.values():frame.loc[frame.index>pivot]*=-7
    changed=forecast(changed_raw,full,altered,ends,**kwargs)
    for key in ['scores','weights']:pd.testing.assert_frame_equal(predicted[key].loc[:pivot],changed[key].loc[:pivot],check_exact=True)
    prefix=forecast({name:frame.loc[:pivot] for name,frame in raw.items()},full.loc[:pivot],labels.loc[:pivot],ends.loc[:pivot],**kwargs)
    for key in ['scores','weights']:pd.testing.assert_frame_equal(predicted[key].loc[:pivot],prefix[key],check_exact=True)
    global_out=HERE/'runtime/model';global_out.mkdir(parents=True,exist_ok=False)
    predicted['scores'].to_csv(global_out/'learned_scores.csv');predicted['weights'].to_csv(global_out/'weights.csv')
    full.to_csv(global_out/'baseline_scores.csv');labels.to_csv(global_out/'labels.csv');ends.to_csv(global_out/'label_ends.csv')
    for name,frame in predicted['features'].items():frame.to_csv(global_out/(name+'.csv'))
    save(global_out/'training_records.json',predicted['records'])
    save(global_out/'verification.json',dict(months=len(full),columns=len(full.columns),fitted_months=int(predicted['fitted'].sum()),
        fallback_months=int((~predicted['fitted']).sum()),maximum_independent_coefficient_error=predicted['maximum_coefficient_error'],
        future_unfinished_labels_and_features_perturbed_invariant=True,truncated_history_invariant=True,
        latest_training_label_end_not_after_decision=all(r['latest_training_label_end']<=r['decision'] for r in predicted['records'] if r['mode']=='ridge'),
        raw_unknown_filing_not_filled=True,new_market_data_requests=0))
    all_receipts=[]
    for cohort,info in staged.items():
        rules=protocol['cohorts'][cohort];item=info['item'];dates=info['dates'];out=HERE/'runtime'/f'inputs_{cohort}';out.mkdir(exist_ok=False)
        learned=predicted['scores'].reindex(dates);baseline=info['full']
        baseline.to_csv(out/'full.csv');learned.to_csv(out/'learned.csv')
        receipts=[]
        for split in sorted(p for p in (info['root']/'diagnostics').iterdir() if p.is_dir()):
            y=panel(split/'returns.csv');folder=out/'diagnostics'/split.name;folder.mkdir(parents=True)
            y.to_csv(folder/'returns.csv')
            for name,frame in [('full',baseline),('learned',learned)]+[(n,raw[n].reindex(dates)) for n in ALPHA158]:
                frame.reindex(y.index).where(y.notna()).to_csv(folder/(name+'.csv'))
                result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'artifacts'/name),n_groups=5))
                assert result['status']=='ok',result
                receipts.append(dict(cohort=cohort,split=split.name,factor=name,result=result,factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv')))
        save(out/'factor_receipts.json',receipts);all_receipts.extend(receipts)
        source_accounts=read(protocol['inputs'][cohort+'_accounts']['path'])
        accounts=source_accounts['completed_accounts' if cohort=='early' else 'final_accounts']
        prior=[a for a in accounts if a['policy']=='combined'];assert len(prior)==2
        save(out/'prior_full_accounts.json',prior)
        schedule=pd.DataFrame(dict(decision=item['calendars']['monthly']['decisions'],execution=item['calendars']['monthly']['executions'],learned=1.))
        schedule.to_csv(out/'budget_schedule.csv',index=False)
        entries=[]
        for old in info['bridge']['sources']:
            entry=deepcopy(old);symbol=entry['symbol'];path=out/(symbol+'.csv')
            with open(old['path'],newline='') as src,path.open('w',newline='') as dst:
                reader=csv.DictReader(src);writer=csv.DictWriter(dst,fieldnames=reader.fieldnames+['score_monthly_full','score_monthly_learned']);writer.writeheader()
                for row in reader:
                    date=pd.Timestamp(row[reader.fieldnames[0]])
                    row['score_monthly_full']=row['score_monthly_combined']
                    value=learned.at[date,symbol] if date in learned.index and symbol in learned else np.nan
                    row['score_monthly_learned']=repr(float(value)) if pd.notna(value) else ''
                    writer.writerow(row)
            entry['path']=str(path);entry['columns'].update(score_monthly_full='score_monthly_full',score_monthly_learned='score_monthly_learned');entries.append(entry)
        bridge=out/'bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False))
        save(out/'base_config.json',read(item['base_config']))
        item.update(bridge=str(bridge),bridge_sha256=sha(bridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),
            input_hashes={x['path']:sha(x['path']) for x in entries},budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),
            score_policy='full',prior_run=next(a['run_dir'] for a in prior if a['cost']=='standard'))
        dependencies=dict(info['original']['source_and_input_hashes']);dependencies.update(info['feature_deps']);dependencies.update({v['path']:v['sha256'] for v in protocol['inputs'].values()})
        if amended:
            dependencies[str(HERE/'learner.py')]=amended['current_learner_sha256']
            dependencies[str(HERE/'implementation_amendment.json')]=sha(HERE/'implementation_amendment.json')
            dependencies[amended['original_learner_archive']]=amended['original_learner_sha256']
        for f in [Path(__file__),info['source'],out/'full.csv',out/'learned.csv',out/'budget_schedule.csv',global_out/'weights.csv',global_out/'training_records.json']:
            dependencies[str(f)]=sha(f)
        (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes())
        save(out/'prepared.json',dict(cohort=cohort,protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=dependencies,markets={'US':item}))
        print('PREPARED',cohort,'diagnostics',len(receipts),'fitted',int(predicted['fitted'].reindex(dates).sum()),'of',len(dates),'months',flush=True)
    save(HERE/'screen_summary.json',dict(factor_analysis_calls=len(all_receipts),results=all_receipts,new_market_data_requests=0,production_eligible=False))


if __name__=='__main__':main()
