"""Native factor residualization/diagnostics and lossless quote-field staging."""
from pathlib import Path
from copy import deepcopy
import csv
import json
import numpy as np
import pandas as pd
import yaml
from scipy.stats import spearmanr
from src.factors.registry import Registry
from src.quantlib.neutralization import neutralize_factor
from src.tools.factor_analysis_tool import FactorAnalysisTool
from common import HERE,ROOT,STUDIES,read,save,sha


def main():
    protocol=read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for v in protocol['inputs'].values():assert sha(v['path'])==v['sha256'],v['path']
    members=read(protocol['inputs']['sectors']['path'])['rows']
    codes=[r['symbol']+'.US' for r in members]
    sectors=pd.Series({r['symbol']+'.US':r['sector'] for r in members})
    assert sectors.notna().all() and len(sectors)==505
    registry=Registry();save(HERE/'registry_metadata.json',{f:registry.get(f).meta for f in protocol['factor_ids']})
    all_receipts=[]
    for cohort,rules in protocol['cohorts'].items():
        source=Path(protocol['inputs'][rules['prepared_input']]['path'])
        original=read(source);item=deepcopy(original['markets']['US'])
        for p,h in original['source_and_input_hashes'].items():assert sha(p)==h,p
        for p,h in item['input_hashes'].items():assert sha(p)==h,p
        bridge=yaml.safe_load(Path(item['bridge']).read_text())
        dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions'])
        full=pd.DataFrame(np.nan,index=dates,columns=codes)
        for entry in bridge['sources']:
            if entry['symbol'] not in full:continue
            q=pd.read_csv(entry['path'],index_col=0,parse_dates=True,float_precision='round_trip')
            full[entry['symbol']]=q['score_monthly_combined'].reindex(dates)
        groups=pd.DataFrame(np.tile(sectors.reindex(codes).to_numpy(),(len(dates),1)),index=dates,columns=codes)
        result=neutralize_factor(full,categorical_controls={'fixed2020_sector':groups},method='ols',
            standardize=False,control_selection='explicit',min_observations=10,min_residual_dof=2)
        residual=result.residuals
        pd.testing.assert_frame_equal(full.notna(),residual.notna())
        assert all(r['status']=='ok' for r in result.diagnostics)
        maximum=0.;max_sector_mean=0.
        for date in dates:
            score=full.loc[date];group=groups.loc[date]
            expected=score-score.groupby(group).transform('mean')
            maximum=max(maximum,float((residual.loc[date]-expected).abs().max()))
            max_sector_mean=max(max_sector_mean,float(residual.loc[date].groupby(group).mean().abs().max()))
        assert maximum<1e-12 and max_sector_mean<1e-12
        pivot=dates[len(dates)//2];altered=full.copy();altered.loc[altered.index>pivot]*=7
        other=neutralize_factor(altered,categorical_controls={'fixed2020_sector':groups},standardize=False).residuals
        pd.testing.assert_frame_equal(residual.loc[:pivot],other.loc[:pivot],check_exact=True)
        out=HERE/'runtime'/f'inputs_{cohort}';out.mkdir(parents=True,exist_ok=False)
        full.to_csv(out/'full.csv');residual.to_csv(out/'residual.csv');groups.to_csv(out/'sectors.csv')
        save(out/'neutralization_diagnostics.json',result.diagnostics)
        save(out/'transform_verification.json',dict(independent_sector_demean_max_error=maximum,
            maximum_residual_sector_mean=max_sector_mean,future_rows_perturbed_invariant=True,
            eligibility_unchanged=True,months=len(dates),universe_columns=505,
            signed_score_rank_correlation=float(np.mean([spearmanr(full.loc[d].dropna(),residual.loc[d].dropna()).statistic for d in dates]))))
        if cohort=='early':
            prior=STUDIES/'us_pre2021_multifactor_native_20261111_v1/runtime/inputs_v1/disclosed_predecessor/diagnostics'
            old_receipts=read(source.parent.parent/'inputs_v1/factor_receipts.json')
        else:
            prior=source.parent/'diagnostics';old_receipts=read(source.parent/'factor_receipts.json')
        labels=pd.read_csv(prior/'all/returns.csv',index_col=0,parse_dates=True,float_precision='round_trip').reindex(index=dates,columns=codes)
        receipts=[]
        for split_folder in sorted(p for p in prior.iterdir() if p.is_dir()):
            labels_split=pd.read_csv(split_folder/'returns.csv',index_col=0,parse_dates=True,float_precision='round_trip').reindex(columns=codes)
            folder=out/'diagnostics'/split_folder.name;folder.mkdir(parents=True)
            labels_split.to_csv(folder/'returns.csv')
            for name,frame in [('full',full),('residual',residual)]:
                f=frame.reindex(labels_split.index).where(labels_split.notna());f.to_csv(folder/(name+'.csv'))
                r=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'artifacts'/name),n_groups=5))
                assert r['status']=='ok',r
                receipts.append(dict(cohort=cohort,split=split_folder.name,factor=name,result=r,factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv')))
        save(out/'factor_receipts.json',receipts);all_receipts.extend(receipts)
        save(out/'prior_factor_receipts.json',old_receipts)
        original_accounts=read(protocol['inputs'][cohort+'_accounts']['path'])
        accounts=original_accounts['completed_accounts'] if cohort=='early' else original_accounts['final_accounts']
        baseline=[a for a in accounts if a['policy']=='combined'];assert len(baseline)==2
        save(out/'prior_full_accounts.json',baseline)
        schedule=pd.DataFrame(dict(decision=item['calendars']['monthly']['decisions'],execution=item['calendars']['monthly']['executions'],residual=1.))
        schedule.to_csv(out/'budget_schedule.csv',index=False)
        entries=[]
        for old in bridge['sources']:
            entry=deepcopy(old);symbol=entry['symbol'];path=out/(symbol+'.csv')
            with open(old['path'],newline='') as src,path.open('w',newline='') as dst:
                reader=csv.DictReader(src);fields=reader.fieldnames+['score_monthly_full','score_monthly_residual'];writer=csv.DictWriter(dst,fieldnames=fields);writer.writeheader()
                for row in reader:
                    stamp=pd.Timestamp(row[reader.fieldnames[0]])
                    row['score_monthly_full']=row['score_monthly_combined']
                    value=residual.at[stamp,symbol] if stamp in residual.index and symbol in residual else np.nan
                    row['score_monthly_residual']=repr(float(value)) if pd.notna(value) else ''
                    writer.writerow(row)
            entry['path']=str(path);entry['columns'].update(score_monthly_full='score_monthly_full',score_monthly_residual='score_monthly_residual');entries.append(entry)
        newbridge=out/'bridge.yaml';newbridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False))
        cfg=read(item['base_config']);save(out/'base_config.json',cfg)
        item.update(bridge=str(newbridge),bridge_sha256=sha(newbridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),
            input_hashes={x['path']:sha(x['path']) for x in entries},budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),score_policy='full',prior_run=next(a['run_dir'] for a in baseline if a['cost']=='standard'))
        dependencies=dict(original['source_and_input_hashes'])
        dependencies.update({v['path']:v['sha256'] for v in protocol['inputs'].values()})
        for f in [Path(__file__),source,prior/'all/returns.csv',out/'full.csv',out/'residual.csv',out/'budget_schedule.csv']:dependencies[str(f)]=sha(f)
        (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes())
        save(out/'prepared.json',dict(cohort=cohort,protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=dependencies,markets={'US':item}))
        print('PREPARED',cohort,'diagnostics',len(receipts),'months',len(dates),'quote frames',len(entries),'transform error',maximum,flush=True)
    save(HERE/'screen_summary.json',dict(factor_analysis_calls=len(all_receipts),results=all_receipts,new_market_data_requests=0,production_eligible=False))


if __name__=='__main__':main()
