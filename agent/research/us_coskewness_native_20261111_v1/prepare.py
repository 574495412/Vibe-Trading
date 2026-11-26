"""Compute native factor moments, Registry scores and official diagnostics; stage native inputs."""
import csv,json,math
from copy import deepcopy
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from backtest.loaders.coskew_inputs import trailing_coskewness
from backtest.loaders.monthly_volatility_inputs import session_returns,read_french_daily
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool
from common import HERE,read,save,sha


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def stage(item,frames,out):
    bridge=yaml.safe_load(Path(item['bridge']).read_text());entries=[]
    for original in bridge['sources']:
        entry=deepcopy(original);symbol=entry['symbol'];path=out/(symbol+'.csv')
        with open(original['path'],newline='') as src,path.open('w',newline='') as dst:
            reader=csv.DictReader(src);fields=reader.fieldnames+['score_monthly_common','score_monthly_augmented']
            assert len(fields)==len(set(fields))
            writer=csv.DictWriter(dst,fieldnames=fields);writer.writeheader()
            for row in reader:
                day=pd.Timestamp(row[reader.fieldnames[0]])
                for name in ('common','augmented'):
                    frame=frames[name];v=frame.at[day,symbol] if day in frame.index and symbol in frame else np.nan
                    row['score_monthly_'+name]=repr(float(v)) if pd.notna(v) else ''
                writer.writerow(row)
        entry['path']=str(path);entry['columns'].update(score_monthly_common='score_monthly_common',score_monthly_augmented='score_monthly_augmented');entries.append(entry)
    path=out/'bridge.yaml';path.write_text(yaml.safe_dump({'sources':entries},sort_keys=False))
    save(out/'base_config.json',read(item['base_config']))
    calendar=item['calendars']['monthly']
    pd.DataFrame(dict(decision=calendar['decisions'],execution=calendar['executions'],common=1.,augmented=1.)).to_csv(out/'budget_schedule.csv',index=False)
    item.update(bridge=str(path),bridge_sha256=sha(path),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),
        input_hashes={e['path']:sha(e['path']) for e in entries},budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'))
    return item


def main():
    p=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for value in p['inputs'].values():assert sha(value['path'])==value['sha256'],value['path']
    registry=Registry();save(HERE/'registry_metadata.json',{f:registry.get(f).meta for f in p['factor_ids']})
    french=read_french_daily(p['inputs']['french_daily']['path'],expected_vintage='202609')
    all_receipts=[];stored={};labels={};origins={};dedup=[]
    for cohort in ('early','later','continuous'):
        original=read(p['inputs'][cohort+'_prepared']['path']);item=deepcopy(original['markets']['US'])
        for mapping in (original['source_and_input_hashes'],item['input_hashes']):
            for path,h in mapping.items():assert sha(path)==h,path
        dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions'])
        out=HERE/f'runtime/inputs_{cohort}';out.mkdir(parents=True,exist_ok=False)
        if cohort!='continuous':
            labels[cohort]=panel(p['inputs'][cohort+'_label_source']['path']);codes=labels[cohort].columns
            full=pd.DataFrame(np.nan,index=dates,columns=codes)
            for entry in yaml.safe_load(Path(item['bridge']).read_text())['sources']:
                if entry['symbol'] in codes:full[entry['symbol']]=panel(entry['path'])['score_monthly_full'].reindex(dates)
            close_path=Path(p['inputs']['early_close']['path']) if cohort=='early' else Path(read(p['inputs']['later_manifest']['path'])['reference_path'])
            close=panel(close_path).reindex(columns=codes)
            for s,day in [('CARR.US','2020-04-03'),('OTIS.US','2020-04-03'),('VNT.US','2020-10-09')]:close.loc[close.index<day,s]=np.nan
            returns,_=session_returns(close,market='XNYS');m=french['Mkt-RF'].reindex(returns.index);rf=french['RF'].reindex(returns.index)
            moments=trailing_coskewness(returns,m,rf,dates)
            raw=registry.compute('core_equity_neg_coskewness_12m',dict(close=close.reindex(dates),coskew_cross=moments['cross'],coskew_stock_second=moments['stock_second'],coskew_market_second=moments['market_second'])).where(full.notna())
            common=full.where(raw.notna());base=common.rank(axis=1,pct=True);rank=raw.rank(axis=1,pct=True)
            augmented=combine_factors({'base':base,'coskew':rank},method='explicit',weights={'base':.75,'coskew':.25},standardize=False).composite.reindex(index=dates,columns=codes)
            np.testing.assert_allclose(augmented,.75*base+.25*rank,atol=1e-15,rtol=0,equal_nan=True)
            frames=dict(full=full,common=common,raw_coskew=raw,augmented=augmented)
            # Scalar log transforms and sums, independent of the vectorized adapter.
            max_error=0.;checks=0
            for day in dates:
                start=(day.to_period('M')-11).start_time;window=returns.loc[start:day]
                ids=window.index
                for s in raw.columns[raw.loc[day].notna()]:
                    x=[math.log1p(float(window.at[d,s]))-math.log1p(float(rf.at[d])) for d in ids]
                    y=[math.log1p(float(m.at[d]+rf.at[d]))-math.log1p(float(rf.at[d])) for d in ids]
                    mx=sum(x)/len(x);my=sum(y)/len(y);x=[v-mx for v in x];y=[v-my for v in y]
                    expected=-(sum(a*b*b for a,b in zip(x,y))/len(x))/math.sqrt(sum(a*a for a in x)/len(x))/(sum(b*b for b in y)/len(y))
                    error=abs(expected-raw.at[day,s]);assert error<1e-11,(cohort,day,s,error)
                    max_error=max(max_error,error);checks+=1
            pivot=pd.Timestamp('2021-12-31' if cohort=='early' else '2024-12-31')
            changed_r=returns.copy();changed_m=m.copy();changed_rf=rf.copy()
            changed_r.loc[changed_r.index>pivot]=.02;changed_m.loc[changed_m.index>pivot]=-.01;changed_rf.loc[changed_rf.index>pivot]=.0002
            changed=trailing_coskewness(changed_r,changed_m,changed_rf,dates)
            for name in ('cross','stock_second','market_second'):
                pd.testing.assert_frame_equal(moments[name].loc[:pivot],changed[name].loc[:pivot],check_exact=True)
            for name in ('cross','stock_second','market_second'):moments[name].to_csv(out/(name+'.csv'))
            save(out/'moment_verification.json',dict(coverage=moments['coverage'],independent_scalar_stock_months=checks,maximum_normalized_error=max_error,
                future_mutation_does_not_change_past=True,original_eligible_stock_months=int(full.notna().sum().sum()),common_stock_months=int(common.notna().sum().sum()),
                common_min=int(common.notna().sum(axis=1).min()),common_max=int(common.notna().sum(axis=1).max())))
            old_scores={'full':full,'delay':panel(p['inputs'][cohort+'_delay']['path'])}
            old_scores.update({name:panel(p['inputs'][cohort+'_'+name]['path']) for name in ('raw_momentum','raw_acceleration','raw_filing')})
            for name,old in old_scores.items():
                a=raw.rank(axis=1,pct=True);b=old.reindex(index=a.index,columns=a.columns).rank(axis=1,pct=True)
                mask=a.notna()&b.notna();x=a.to_numpy()[mask.to_numpy()];y=b.to_numpy()[mask.to_numpy()]
                corr=float(np.corrcoef(x,y)[0,1]);dedup.append(dict(cohort=cohort,control=name,paired_stock_months=len(x),pooled_percentile_correlation=corr,duplicate=abs(corr)>.99,variant=abs(corr)>.9))
            root=Path(p['inputs'][cohort+'_label_source']['path']).parent.parent
            splits={d.name:panel(d/'returns.csv') for d in sorted(root.iterdir()) if d.is_dir()}
        else:
            frames={name:pd.concat([stored['early'][name],stored['later'][name]]).reindex(dates) for name in stored['early']}
            labels[cohort]=pd.concat([labels['early'],labels['later']]).reindex(dates)
            splits={'all':labels[cohort]}
            save(out/'moment_verification.json',dict(reuses_original_epoch_moments=True,source_epochs=['early','later'],independent_new_fit_count=0))
        assert not any(d['duplicate'] for d in dedup),'Duplicate factor; retain diagnostics but do not count or trade as new alpha'
        stored[cohort]=frames;receipts=[]
        for name,frame in frames.items():frame.to_csv(out/(name+'.csv'))
        for split,y in splits.items():
            folder=out/'diagnostics'/split;folder.mkdir(parents=True);y.to_csv(folder/'returns.csv')
            for name,frame in frames.items():
                f=frame.reindex(index=y.index,columns=y.columns).where(y.notna());f.to_csv(folder/(name+'.csv'))
                result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'artifacts'/name),n_groups=5))
                assert result['status']=='ok',result
                receipts.append(dict(cohort=cohort,split=split,score=name,result=result,factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv')))
        save(out/'factor_receipts.json',receipts);all_receipts.extend(receipts)
        item=stage(item,frames,out)
        prior=read(p['inputs'][cohort+'_accounts']['path']);prior=[a for a in prior if a['policy']=='full'];save(out/'prior_full_accounts.json',prior)
        item['prior_run']=next(a['run_dir'] for a in prior if a['cost']=='standard')
        deps={**original['source_and_input_hashes'],**{v['path']:v['sha256'] for v in p['inputs'].values()}}
        for f in out.glob('*.csv'):deps[str(f)]=sha(f)
        save(out/'protocol.json',p)
        save(out/'prepared.json',dict(cohort=cohort,protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}))
        print('PREPARED',cohort,'native_factor_calls',len(receipts),'common_stock_months',int(frames['common'].notna().sum().sum()),flush=True)
    save(HERE/'deduplication.json',dedup)
    save(HERE/'screen_summary.json',dict(native_factor_analysis_calls=len(all_receipts),results=all_receipts,new_market_requests=0,new_dividend_requests=0,new_event_requests=0))


if __name__=='__main__':main()
