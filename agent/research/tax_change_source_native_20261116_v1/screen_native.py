"""Native Registry-owned feature diagnostics and isolated SDM lifecycle."""
import os,json
from pathlib import Path
import numpy as np
import pandas as pd

from common import HERE,read,save,sha,panel
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def main():
    p=read(HERE/'protocol.json');out=HERE/'runtime';raw=panel(out/'raw.csv');dates=raw.index;codes=raw.columns
    for path,digest in read(HERE/'screen_freeze.json')['files'].items():assert sha(path)==digest,path
    labels=panel(out/'labels/labels3m.csv');one=panel(out/'labels/labels1m.csv')
    mature=pd.DatetimeIndex(pd.to_datetime(read(out/'labels/label_verification.json')['mature_decisions']))
    assert len(mature)==40 and len(dates)==42 and len(dates[:21].intersection(mature))==21
    # Reuse scoped cached peer identities,not a new optimized source basket.
    catalog=read(p['inputs']['peer_catalog']);names=sorted({r['peer']for k in ['compared','skipped']for r in catalog[k]})
    names+= [str(HERE.parent/'return_on_equity_source_native_20261116_v1/runtime/analysis/raw.csv'),str(HERE.parent/'medium_reversal_source_native_20261116_v1/runtime/raw.csv')]
    virtual=[n for n in names if n.startswith('cached_Alpha158_model_input:')]
    real=sorted({n for n in names if not n.startswith('cached_')and Path(n).is_file()})
    compared=[];skipped=[];peer_hashes={n:sha(n)for n in real}
    def peers():
        for name in real:yield name,panel(name)
        if virtual:
            bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz'
            axes_path=bundle.parent/'baseline.csv';axes=panel(axes_path)
            peer_hashes[str(bundle)]=sha(bundle);peer_hashes[str(axes_path)]=sha(axes_path)
            with np.load(bundle)as data:
                for name in virtual:yield name,pd.DataFrame(data[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
    for name,frame in peers():
        if not frame.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_index'));continue
        frame=frame.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce')
        common=(raw.notna()&frame.notna()).sum(axis=1)
        corr=raw.corrwith(frame,axis=1,method='pearson').where(common>=30).dropna()
        if len(corr)<20:skipped.append(dict(peer=name,reason='fewer_than20dates_with30jointstocks'));continue
        compared.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope='Declaredcachedpeers;notentireRegistry'))
    save(out/'peer_dependencies.json',peer_hashes)
    store=out/'sdm';store.mkdir(exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    meta=Registry().get(p['factor_id']).meta
    registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=p['factor_id']+'_'+HERE.name,
        universe='equity_us',source_url=p['source'],source_paper='ThomasZhang2011viaPinnedOpenSourceAP;fullpaperunread',
        formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required'],decay_horizon=63,
        intended_use='QuarterlyTaxChangeResearch;notacceptedalpha',limitations=';'.join(p['source_differences']),
        developer='LocalVibeResearch',model_version=HERE.name))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok'
    coverage=bool((raw.loc[mature].notna()&labels.loc[mature].notna()).sum(axis=1).ge(50).all()
        and read(HERE/'input_verification.json')['metadata_error_issuers']==0)
    receipts=[];summaries={};requests=[]
    if coverage:
        for name,subset in [('all',mature),('first_half',dates[:21].intersection(mature)),('second_half',dates[21:].intersection(mature))]:
            requests.append(('primary3m_'+name,subset,labels))
        for phase in range(3):requests.append(('nonoverlap3m_phase'+str(phase),dates[phase::3].intersection(mature),labels))
        for name,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:requests.append(('secondary1m_'+name,subset,one))
        for name,subset,returns in requests:
            folder=out/'diagnostics'/name;folder.mkdir(parents=True)
            raw.loc[subset].to_csv(folder/'factor.csv');returns.loc[subset].to_csv(folder/'returns.csv')
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
            receipts.append(dict(name=name,rows=len(subset),result=result));save(out/'factor_receipts.json',receipts)
            assert result['status']=='ok',result;summaries[name]=read(folder/'analysis/ic_summary.json')
    keys=['primary3m_all','primary3m_first_half','primary3m_second_half']
    gate=coverage and len(summaries)==9 and all(summaries[key]['ic_mean']>.03 and summaries[key]['ir']>.5
        and summaries[key]['ic_positive_ratio']>.55 and summaries[key]['ic_count']>=minimum for key,minimum in zip(keys,[24,12,12],strict=True))
    if not(gate and not duplicate):
        disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],reason='FrozenChTaxprimary3calendar-month coverage/predictive/dedupgatefailed;retainfailure;secondaryhorizon/phasescannotrescue.'))
        assert disabled['status']=='ok';save(out/'sdm_disable.json',disabled)
    save(HERE/'screen_results.json',dict(summaries=summaries,input_coverage_gate=coverage,predictive_gate=bool(gate),duplicate=duplicate,
        conditional_account_admission=bool(gate and not duplicate),actual_factor_analysis_calls=len(receipts),
        prediction_rows=dict(primary_all=40,primary_first=21,primary_second=19,secondary_all=42),
        overlapping_group_index_not_funded_NAV=True,new_accounts=0,new_benches=0,goal_complete=False))
    print('TAX_SCREEN',summaries,'coverage',coverage,'duplicate',duplicate,flush=True)


if __name__=='__main__':main()
