"""Source-conditioned annual D1 through native inputs/Registry/combination tools."""
from pathlib import Path
from copy import deepcopy
import csv,json
import numpy as np
import pandas as pd
import yaml
from scipy.stats import spearmanr
from backtest.loaders.price_delay_inputs import annual_price_delay
from backtest.loaders.monthly_volatility_inputs import read_french_daily,session_returns
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool
from common import HERE,ROOT,read,save,sha


def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for v in protocol['inputs'].values():assert sha(v['path'])==v['sha256'],v['path']
    registry=Registry();save(HERE/'registry_metadata.json',{f:registry.get(f).meta for f in protocol['factor_ids']})
    french=read_french_daily(protocol['inputs']['french_daily']['path'],expected_vintage='202609');all_receipts=[]
    for cohort,rules in protocol['cohorts'].items():
        source=Path(protocol['inputs'][cohort+'_prepared']['path']);original=read(source);item=deepcopy(original['markets']['US'])
        for path,h in original['source_and_input_hashes'].items():assert sha(path)==h,path
        for path,h in item['input_hashes'].items():assert sha(path)==h,path
        dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);bridge=yaml.safe_load(Path(item['bridge']).read_text())
        labels=panel(protocol['inputs'][cohort+'_label_source']['path']);codes=labels.columns
        full=pd.DataFrame(np.nan,index=dates,columns=codes)
        for entry in bridge['sources']:
            if entry['symbol'] in full:full[entry['symbol']]=panel(entry['path'])['score_monthly_full'].reindex(dates)
        if cohort=='early':close_path=Path(protocol['inputs']['early_close']['path'])
        else:close_path=Path(read(protocol['inputs']['later_manifest']['path'])['reference_path'])
        close=panel(close_path).reindex(columns=codes)
        for symbol,start in [('CARR.US','2020-04-03'),('OTIS.US','2020-04-03'),('VNT.US','2020-10-09')]:close.loc[close.index<start,symbol]=np.nan
        returns,_=session_returns(close,market='XNYS')
        market=french['Mkt-RF'].reindex(returns.index);rf=french['RF'].reindex(returns.index)
        moments=annual_price_delay(returns,market,rf,dates)
        # Independent scalar R2restricted=corr(y,m)^2 and normal-equation full
        # projection; no duplicate call to native least-squares for this oracle.
        maximum=0.;checks=0
        for record in moments['coverage']:
            first=next(d for d in dates if (d.year if d.month>=7 else d.year-1)==record['fit_year'])
            mask=(returns.index>=record['start'])&(returns.index<=record['end'])
            x=np.column_stack([np.ones(mask.sum()),*[market.shift(i).loc[mask].to_numpy() for i in range(5)]])
            for symbol in codes[moments['full'].loc[first].notna()]:
                y=returns[symbol].loc[mask].to_numpy()-rf.loc[mask].to_numpy();sst=sum((y-y.mean())**2)
                r0=float(np.corrcoef(y,x[:,1])[0,1]**2)
                b=np.linalg.solve(x.T@x,x.T@y);r1=1-float(sum((y-x@b)**2))/sst
                error=max(abs(r0-moments['restricted'].at[first,symbol]),abs(r1-moments['full'].at[first,symbol]));maximum=max(maximum,error);checks+=1
                assert error<2e-10
        pivot=pd.Timestamp('2020-06-30' if cohort=='early' else '2023-06-30');rr=returns.copy();mm=market.copy()
        rr.loc[rr.index>pivot]*=-13;mm.loc[mm.index>pivot]*=11
        changed=annual_price_delay(rr,mm,rf,dates);unchanged_until=pd.Timestamp(pivot.year+1,6,30)
        for name in ['restricted','full']:pd.testing.assert_frame_equal(moments[name].loc[:unchanged_until],changed[name].loc[:unchanged_until],check_exact=True)
        raw=registry.compute('core_equity_price_delay',dict(close=close.reindex(dates),delay_r2_restricted=moments['restricted'],delay_r2_full=moments['full'])).where(full.notna())
        common=full.where(raw.notna());base_rank=common.rank(axis=1,pct=True);delay_rank=raw.rank(axis=1,pct=True)
        augmented=combine_factors({'base':base_rank,'delay':delay_rank},method='explicit',weights={'base':.75,'delay':.25},standardize=False).composite.reindex(index=dates,columns=codes)
        pd.testing.assert_frame_equal(augmented.notna(),common.notna());pd.testing.assert_frame_equal(raw.notna(),common.notna())
        np.testing.assert_allclose(augmented.to_numpy(),(.75*base_rank+.25*delay_rank).to_numpy(),atol=1e-15,rtol=0,equal_nan=True)
        out=HERE/'runtime'/f'inputs_{cohort}';out.mkdir(parents=True,exist_ok=False)
        for name,frame in [('full',full),('common',common),('augmented',augmented),('raw_delay',raw),('r2_restricted',moments['restricted']),('r2_full',moments['full'])]:frame.to_csv(out/(name+'.csv'))
        save(out/'annual_fit_verification.json',dict(coverage=moments['coverage'],independent_asset_year_fits=checks,maximum_independent_r2_error=maximum,future_inputs_do_not_revise_fit_used_until_following_June=True,
            original_eligible_stock_months=int(full.notna().sum().sum()),common_stock_months=int(common.notna().sum().sum()),common_min=int(common.notna().sum(axis=1).min()),common_max=int(common.notna().sum(axis=1).max()),
            native_explicit_combination_scalar_parity=True,positive_direction_frozen=True,independent_annual_fit_versions=len(moments['coverage'])))
        receipts=[];root=Path(protocol['inputs'][cohort+'_label_source']['path']).parent.parent
        for split in sorted(x for x in root.iterdir() if x.is_dir()):
            y=panel(split/'returns.csv');folder=out/'diagnostics'/split.name;folder.mkdir(parents=True);y.to_csv(folder/'returns.csv')
            for name,frame in [('full',full),('common',common),('raw_delay',raw),('augmented',augmented)]:
                frame.reindex(y.index).where(y.notna()).to_csv(folder/(name+'.csv'))
                result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'artifacts'/name),n_groups=5))
                assert result['status']=='ok',result
                receipts.append(dict(cohort=cohort,split=split.name,score=name,result=result,factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv')))
        save(out/'factor_receipts.json',receipts);all_receipts.extend(receipts)
        schedule=pd.DataFrame(dict(decision=item['calendars']['monthly']['decisions'],execution=item['calendars']['monthly']['executions'],common=1.,augmented=1.));schedule.to_csv(out/'budget_schedule.csv',index=False)
        entries=[]
        for old in bridge['sources']:
            entry=deepcopy(old);symbol=entry['symbol'];path=out/(symbol+'.csv')
            with open(old['path'],newline='') as src,path.open('w',newline='') as dst:
                reader=csv.DictReader(src);fields=reader.fieldnames+['score_monthly_common','score_monthly_augmented'];writer=csv.DictWriter(dst,fieldnames=fields);writer.writeheader()
                for row in reader:
                    day=pd.Timestamp(row[reader.fieldnames[0]])
                    for name,frame in [('common',common),('augmented',augmented)]:
                        v=frame.at[day,symbol] if day in frame.index and symbol in frame else np.nan;row['score_monthly_'+name]=repr(float(v)) if pd.notna(v) else ''
                    writer.writerow(row)
            entry['path']=str(path);entry['columns'].update(score_monthly_common='score_monthly_common',score_monthly_augmented='score_monthly_augmented');entries.append(entry)
        nb=out/'bridge.yaml';nb.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False));save(out/'base_config.json',read(item['base_config']))
        prior=read(protocol['inputs'][cohort+'_accounts']['path']);save(out/'prior_full_accounts.json',prior)
        item.update(bridge=str(nb),bridge_sha256=sha(nb),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),input_hashes={e['path']:sha(e['path']) for e in entries},budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),prior_run=next(a['run_dir'] for a in prior if a['cost']=='standard'))
        deps={**original['source_and_input_hashes'],**{v['path']:v['sha256'] for v in protocol['inputs'].values()}}
        for f in [close_path,out/'full.csv',out/'common.csv',out/'augmented.csv',out/'raw_delay.csv',out/'annual_fit_verification.json',out/'budget_schedule.csv']:deps[str(f)]=sha(f)
        save(out/'prepared.json',dict(cohort=cohort,protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}));save(out/'protocol.json',protocol)
        print('PREPARED',cohort,'new native factor calls',len(receipts),'annual scalar fits',checks,'max_error',maximum,'common_stock_months',int(common.notna().sum().sum()),flush=True)
    save(HERE/'screen_summary.json',dict(native_factor_analysis_calls=len(all_receipts),results=all_receipts,new_market_requests=0))

if __name__=='__main__':main()
