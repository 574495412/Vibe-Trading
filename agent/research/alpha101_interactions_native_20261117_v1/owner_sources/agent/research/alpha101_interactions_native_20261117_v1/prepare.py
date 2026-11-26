"""Actual supported input/Registry/factor_analysis chain for a bounded batch."""
from datetime import datetime,timezone
from pathlib import Path
import json,os
import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from backtest.loaders.alpha101_inputs import alpha101_snapshots,alpha101_unit_boundaries,SUPPORTED
from backtest.loaders.next_month_price_labels import session_horizon_price_returns
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
from freeze import HERE,RESEARCH,read,save,sha

def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    assert not(HERE/'runtime').exists()
    p=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze.json')
    for path,h in{**frozen['files'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    paths={k:Path(v['path'])for k,v in p['inputs'].items()};out=HERE/'runtime';out.mkdir()
    baseline=panel(paths['baseline']);prices=panel(paths['price']);blocked=panel(paths['nonordinary']);monthly_labels=panel(paths['monthly_labels'])
    assert baseline.shape==(42,495)and monthly_labels.index.equals(baseline.index)and monthly_labels.columns.equals(baseline.columns)
    cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2027-12-31');start=prices.index.get_loc('2023-03-31');end=prices.index.get_loc('2026-09-30')
    primary=prices.index[np.arange(start,end-5+1,5)];monthly=baseline.index;dates=primary.union(monthly).sort_values()
    current=baseline.reindex(dates,method='ffill');current.to_csv(out/'asof_baseline.csv')
    clocks=pd.Series([cal.session_close(day)+pd.Timedelta(minutes=5)for day in dates],index=dates)
    save(out/'decision_clocks.json',{str(d.date()):pd.Timestamp(v).isoformat()for d,v in clocks.items()})
    fields=['open','high','low','close'];data=ds.dataset(paths['nominal_source']).to_table(
        columns=['historical_symbol','date','error']+['nominal_candidate_'+k for k in fields],
        filter=ds.field('historical_symbol').isin([s[:-3]for s in baseline.columns])).to_pandas()
    assert data.error.isna().all();data['date']=pd.to_datetime(data.date);data['symbol']=data.historical_symbol+'.US'
    ohlc={k:data.pivot(index='date',columns='symbol',values='nominal_candidate_'+k).astype(float).reindex(index=prices.index,columns=baseline.columns).rename_axis(index=None,columns=None)for k in fields}
    volume=panel(paths['volume']).reindex_like(prices)
    events=read(paths['unit_events']);boundaries=alpha101_unit_boundaries(prices.index,prices.columns,events['pure_splits']+events['nonordinary'])
    for name,value in{**ohlc,'volume':volume,'unit_boundaries':boundaries}.items():value.to_csv(out/(name+'.csv'))
    native5=session_horizon_price_returns(prices,primary,event_mask=blocked,horizon=5)
    assert all(r['end']is not None for r in native5['windows'])
    native5['returns'].to_csv(out/'labels5.csv');save(out/'label5_windows.json',native5['windows'])
    save(out/'calendar.json',dict(primary=[str(d.date())for d in primary],monthly=[str(d.date())for d in monthly],union=[str(d.date())for d in dates],primary_count=len(primary),monthly_count=len(monthly)))
    print('INPUTS_READY',len(primary),len(monthly),len(dates),'decisions',flush=True)
    reg=Registry();native=alpha101_snapshots(ohlc,volume,boundaries,decision_clocks=clocks,eligible=current.notna(),registry=reg,identifiers=p['factors'])
    save(out/'Registry_calls.json',dict(actual_calls=native['registry_calls'],errors=native['registry_errors'],ledger=native['ledger']))
    for name,score in native['scores'].items():score.to_csv(out/(name+'.csv'));native['support'][name].to_csv(out/(name+'_support.csv'))
    save(out/'registry_metadata.json',{name:reg.get(name).meta for name in p['factors']})
    # Actual native future/truncation recomputations on three fixed anchors.
    proofs=[]
    for day in[dates[0],dates[len(dates)//2],dates[-1]]:
        altered={k:v.copy()for k,v in ohlc.items()}
        for value in altered.values():value.loc[value.index>day]*=17
        av=volume.copy();av.loc[av.index>day]*=29
        local_clocks=clocks.loc[[day]];local_eligible=current.loc[[day]].notna()
        future=alpha101_snapshots(altered,av,boundaries,decision_clocks=local_clocks,eligible=local_eligible,registry=reg,identifiers=p['factors'])
        short=alpha101_snapshots({k:v.loc[:day]for k,v in ohlc.items()},volume.loc[:day],boundaries.loc[:day],decision_clocks=local_clocks,eligible=local_eligible,registry=reg,identifiers=p['factors'])
        assert not future['registry_errors']and not short['registry_errors']
        for name in p['factors']:
            for changed in[future,short]:pd.testing.assert_frame_equal(native['scores'][name].loc[[day]],changed['scores'][name],check_exact=True)
        proofs.append(dict(decision=str(day.date()),future_price_and_volume_cells_changed=int((prices.index>day).sum()*len(prices.columns)*5),
            exact_score_cells_each_comparison=len(p['factors'])*len(prices.columns),actual_Registry_calls=future['registry_calls']+short['registry_calls']))
    save(out/'prefix_checks.json',dict(anchors=proofs,actual_native_recomputations=sum(r['actual_Registry_calls']for r in proofs),future_and_truncation_exact=True,scope='Three actual anchors,not every historical snapshot'))
    # Scoped cached comparisons at original42monthly dates;pair comparisons on175primary dates.
    catalog=read(paths['peer_catalog']);peers={r['peer']for section in['compared','skipped']for r in catalog[section]}
    peers.add(str(RESEARCH/'factor_momentum_native_20261117_v1/runtime/raw.csv'))
    for prior in ['alpha101_023','alpha101_024','alpha101_060']:peers.add(str(RESEARCH/'alpha101_bounded_native_20261116_v1/runtime'/f'{prior}.csv'))
    for prior in ['alpha101_013','alpha101_040','alpha101_053']:peers.add(str(RESEARCH/'alpha101_volume_range_native_20261117_v1/runtime'/f'{prior}.csv'))
    peers.add(str(RESEARCH/'alpha101_volume_range_native_20261117_v1/runtime_exact_cov/core_alpha013_exact_rank_cov.csv'))
    for prior in ['alpha101_001','alpha101_009','alpha101_046']:peers.add(str(RESEARCH/'alpha101_conditional_native_20261117_v1/runtime'/f'{prior}.csv'))
    bundle=RESEARCH/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes=panel(bundle.parent/'baseline.csv');compared={name:[]for name in p['factors']};skipped={name:[]for name in p['factors']};hashes={}
    with np.load(bundle)as archive:
        for path in sorted(peers):
            if path.startswith('cached_Alpha158_model_input:'):other=pd.DataFrame(archive[path.split(':',1)[1]],index=axes.index,columns=axes.columns)
            elif Path(path).is_file():hashes[path]=sha(path);other=panel(path)
            else:
                for name in p['factors']:skipped[name].append(dict(peer=path,reason='cache_absent'))
                continue
            if not other.index.is_unique:
                for name in p['factors']:skipped[name].append(dict(peer=path,reason='duplicate_dates'))
                continue
            for name in p['factors']:
                raw=native['scores'][name].loc[monthly];aligned=other.reindex_like(raw);support=(raw.notna()&aligned.notna()).sum(axis=1)
                corr=raw.corrwith(aligned,axis=1).where(support>=30).dropna()
                if len(corr)<20:skipped[name].append(dict(peer=path,reason='fewer20dates_with30stocks'));continue
                compared[name].append(dict(peer=path,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    pairs=[]
    for i,name in enumerate(p['factors']):
        compared[name].sort(key=lambda r:-r['mean_abs_pearson'])
        for other in p['factors'][i+1:]:
            a=native['scores'][name].loc[primary];b=native['scores'][other].loc[primary];support=(a.notna()&b.notna()).sum(axis=1)
            corr=a.corrwith(b,axis=1).where(support>=30).dropna();pairs.append(dict(factors=[name,other],dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    duplicate={name:any(r['mean_abs_pearson']>.99 for r in compared[name])or any(name in r['factors']and r['mean_abs_pearson']>.99 for r in pairs)for name in p['factors']}
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,pairs=pairs,duplicate=duplicate,peer_hashes=hashes,bundle_sha256=sha(bundle),axes_sha256=sha(bundle.parent/'baseline.csv')))
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    receipts=[];summaries={};states={};registrations={}
    for name in p['factors']:
        meta=reg.get(name).meta
        registered=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=name+'_'+HERE.name,universe='equity_us',source_url=p['source_url'],source_paper='Kakushadzev3/Packtfixedsource;nativeinput/helper adaptations',formula_latex=p['formulas'][name],theme=meta['theme'],columns_required=meta['columns_required'],decay_horizon=5,intended_use='Bounded5session source-factor prediction,not paper profit replication',limitations=';'.join(p['local_differences'])))
        assert registered['status']=='ok';registrations[name]=registered;save(out/'sdm_registrations.json',registrations)
        summaries[name]={};cover={}
        for horizon,subset,labels in[('primary5',primary,native5['returns']),('monthly',monthly,monthly_labels)]:
            score=native['scores'][name].loc[subset];baseline_same=current.loc[subset].where(score.notna());count=(score.notna()&labels.notna()).sum(axis=1);cover[horizon]=dict(passed=bool(count.ge(50).all()),minimum=int(count.min()),maximum=int(count.max()))
            summaries[name][horizon]={}
            if not cover[horizon]['passed']:continue
            middle=len(subset)//2
            for policy,value in[('raw',score),('matched_baseline',baseline_same)]:
                summaries[name][horizon][policy]={}
                for split,part in[('all',subset),('first_half',subset[:middle]),('second_half',subset[middle:])]:
                    folder=out/'diagnostics'/name/horizon/policy/split;folder.mkdir(parents=True)
                    value.loc[part].to_csv(folder/'factor.csv');labels.loc[part].to_csv(folder/'returns.csv')
                    result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
                    receipts.append(dict(factor=name,horizon=horizon,policy=policy,split=split,result=result));save(out/'factor_receipts.json',receipts)
                    assert result['status']=='ok',result
                    summaries[name][horizon][policy][split]=read(folder/'analysis/ic_summary.json')
        primary_summary=summaries[name]['primary5'].get('raw',{})
        predictive=cover['primary5']['passed']and bool(primary_summary)and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if key=='all'else 12)for key,s in primary_summary.items())
        admitted=bool(predictive and not duplicate[name])
        states[name]=dict(coverage=cover,predictive_gate=bool(predictive),duplicate=duplicate[name],conditional_account_admission=admitted,finite_source_snapshots=int(native['scores'][name].notna().sum().sum()))
        if not admitted:
            disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registered['artifact']['id'],reason='Frozen primary5session predictive/coverage/dedup rejected;secondaryhorizon not a rescue'))
            assert disabled['status']=='ok';save(out/(name+'_disable.json'),disabled)
        print('ALPHA101_SCREEN',name,primary_summary.get('all'),'admitted',admitted,flush=True)
    for path,h in{**frozen['files'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    save(HERE/'screen_results.json',dict(completed_at=datetime.now(timezone.utc).isoformat(),states=states,summaries=summaries,actual_factor_analysis_calls=len(receipts),actual_primary_Registry_calls=native['registry_calls'],actual_Registry_errors=len(native['registry_errors']),native_accounts=0,native_benches=0,new_Registry_definitions=0,independent_OOS=False,goal_complete=False,orders=0,services_changed=False))

if __name__=='__main__':main()
