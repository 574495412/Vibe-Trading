"""Native Registry and real factor_analysis, not an account simulator."""
from datetime import datetime,timezone
from pathlib import Path
import os,json
import exchange_calendars as xcals
import numpy as np
import pandas as pd
from src.factors.registry import Registry
from src.quantlib.volume_variability import volume_variability
from src.tools.factor_analysis_tool import FactorAnalysisTool
from common import HERE,ROOT,read,save,sha
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
    assert not(HERE/'runtime').exists();p=read(HERE/'protocol.json');f=read(HERE/'implementation_freeze.json')
    for group in ['owner_hashes','input_hashes']:
        for name,h in f[group].items():assert sha(name)==h,name
    out=HERE/'runtime';out.mkdir();inputs={k:Path(v['path'])for k,v in p['inputs'].items()}
    volume=pd.read_csv(inputs['monthly_volume'],index_col=0,float_precision='round_trip');periods=pd.PeriodIndex(volume.index,freq='M');cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2027-01-01')
    volume.index=pd.DatetimeIndex([cal.sessions_in_range(m.start_time,m.end_time.normalize())[-1]for m in periods]);volume.to_csv(out/'monthly_volume.csv')
    baseline=panel(inputs['baseline']);labels=panel(inputs['labels']);assert baseline.shape==(42,495)and volume.shape==(81,495)
    assert labels.index.equals(baseline.index)and labels.columns.equals(baseline.columns)
    volume=volume.reindex(columns=baseline.columns);registry=Registry();meta=registry.get(p['factor_id']).meta
    save(out/'registry_metadata.json',meta)
    parts=volume_variability(volume);parts['sd'].to_csv(out/'source_sd.csv');parts['finite_months'].to_csv(out/'source_counts.csv')
    rawfull=registry.compute(p['factor_id'],dict(volume=volume));raw=rawfull.reindex(baseline.index).where(baseline.notna());raw.to_csv(out/'raw.csv');baseline.where(raw.notna()).to_csv(out/'matched_baseline.csv')
    prefixchecks=[]
    for cutoff in [baseline.index[0],baseline.index[21],baseline.index[-1]]:
        changed=volume.copy();changed.loc[changed.index>cutoff]*=999
        a=registry.compute(p['factor_id'],dict(volume=changed));b=registry.compute(p['factor_id'],dict(volume=volume.loc[:cutoff]))
        pd.testing.assert_frame_equal(rawfull.loc[:cutoff],a.loc[:cutoff],check_exact=True);pd.testing.assert_frame_equal(rawfull.loc[:cutoff],b,check_exact=True)
        prefixchecks.append(dict(cutoff=str(cutoff.date()),cells=int(b.size),actual_future_and_truncation_exact=True))
    save(out/'source_prefix_checks.json',prefixchecks)
    catalog=read(inputs['peer_catalog']);names=sorted({r['peer']for group in ['compared','skipped']for r in catalog[group]})
    names += [str(HERE.parent/n)for n in ['volume_trend_source_native_20261113_v1/runtime/raw_volume_trend.csv','dollar_volume_source_native_20261115_v1/runtime_v3/raw.csv','share_issuance_source_native_20261115_v1/runtime/raw.csv','earnings_uncertainty_source_native_20261115_v1/runtime/raw.csv']if(HERE.parent/n).exists()]
    bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes=panel(bundle.parent/'baseline.csv');compared=[];skipped=[]
    with np.load(bundle)as archive:
        for name in sorted(set(names)):
            if name.startswith('cached_Alpha158_model_input:'):peer=pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
            elif Path(name).is_file():peer=panel(name)
            else:skipped.append(dict(peer=name,reason='cache absent'));continue
            if not peer.index.is_unique:skipped.append(dict(peer=name,reason='duplicate dates'));continue
            peer=peer.reindex(index=raw.index,columns=raw.columns);support=(peer.notna()&raw.notna()).sum(axis=1);corr=raw.corrwith(peer,axis=1,method='pearson').where(support>=30).dropna()
            if len(corr)<20:skipped.append(dict(peer=name,reason='fewer20dateswith30stocks'));continue
            compared.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope='Supported cached panels,not all Registry definitions',before_accounts=True))
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(ROOT),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    reg=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=p['factor_id']+'_'+HERE.name,universe='equity_us',source_url=p['source_url'],source_paper='OpenSourceAPVolSD/ChordiaSubraAnshuman2001;originalpaperfulltextunread',formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required'],decay_horizon=21,intended_use=p['hypothesis'],limitations=';'.join(p['deviations'])))
    save(out/'sdm_registration.json',reg);assert reg['status']=='ok'
    counts=(raw.notna()&labels.notna()).sum(axis=1);coverage=bool(counts.ge(50).all());receipts=[];summaries={}
    if coverage and not duplicate:
        for policy,values in [('raw',raw),('matched_baseline',baseline.where(raw.notna()))]:
            summaries[policy]={}
            for split,dates in [('all',raw.index),('first_half',raw.index[:21]),('second_half',raw.index[21:])]:
                folder=out/'diagnostics'/policy/split;folder.mkdir(parents=True);values.loc[dates].to_csv(folder/'factor.csv');labels.loc[dates].to_csv(folder/'returns.csv')
                r=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5));receipts.append(dict(policy=policy,split=split,result=r));save(out/'factor_receipts.json',receipts);assert r['status']=='ok',r
                summaries[policy][split]=read(folder/'analysis/ic_summary.json')
    gate=coverage and not duplicate and len(summaries.get('raw',{}))==3 and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if split=='all'else 12)for split,s in summaries.get('raw',{}).items())
    if not gate:
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=reg['artifact']['id'],reason='Frozen monthlyVolSD predictive/coverage/dedup gates rejected;no sign/window rescue'));save(out/'sdm_disable.json',r);assert r['status']=='ok'
    save(HERE/'screen_results.json',dict(completed_at=datetime.now(timezone.utc).isoformat(),summaries=summaries,coverage_gate=coverage,predictive_gate=bool(gate),duplicate=duplicate,conditional_account_admission=bool(gate),actual_factor_analysis_calls=len(receipts),minimum_stocks=int(counts.min()),maximum_stocks=int(counts.max()),finite_factor_cells=int(raw.notna().sum().sum()),native_accounts=0,native_benches=0,goal_complete=False,independent_OOS=False))
    for group in ['owner_hashes','input_hashes']:
        for name,h in f[group].items():assert sha(name)==h,name
    print('NATIVE_VOLSD_SCREEN',summaries.get('raw'),'admitted',gate,flush=True)
if __name__=='__main__':main()
