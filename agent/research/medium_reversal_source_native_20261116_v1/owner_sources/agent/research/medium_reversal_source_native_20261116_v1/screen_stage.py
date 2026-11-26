from pathlib import Path
import os,json,hashlib
import numpy as np
import pandas as pd
from src.tools.factor_analysis_tool import FactorAnalysisTool
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision="round_trip")

def finish(p,fields,raw,labels,dates,codes,registry,out):
    catalog=read(p['inputs']['peer_catalog']);names=sorted({r['peer']for k in ['compared','skipped']for r in catalog[k]})
    virtual=[n for n in names if n.startswith('cached_Alpha158_model_input:')]
    real=[n for n in names if n not in virtual and Path(n).is_file()]
    skipped=[dict(peer=n,reason='previous_derived_peer_not_recomputed')for n in names if n not in virtual and n not in real]
    real=sorted(set(real+[str(HERE.parent/'return_on_equity_source_native_20261116_v1/runtime/analysis/raw.csv'),str(HERE.parent/'us_momrev_native_20261113_v1/runtime/inputs_recent/momrev_old_momentum.csv'),str(HERE.parent/'book_equity_growth_native_20261116_v1/runtime/analysis/raw.csv'),str(HERE.parent/'capex_growth_source_native_20261114_v1/runtime/analysis/raw.csv'),str(HERE.parent/'intangible_source_native_20261113_v1/runtime/raw_rd_market_proxy.csv'),str(HERE.parent/'cash_productivity_source_native_20261114_v1/runtime/analysis/raw.csv'),str(HERE.parent/'market_leverage_source_native_20261114_v1/runtime/analysis/raw.csv'),str(HERE.parent/'us_operating_costs_native_20261112_v1/runtime/inputs_recent/strict_source.csv'),str(HERE.parent/'us_inventory_change_native_20261113_v1/runtime/analysis/raw.csv'),str(HERE.parent/'operating_indicators_source_native_20261114_v1/runtime/analysis/raw.csv'),str(HERE.parent/'sales_inventory_growth_native_20261115_v1/runtime/analysis/raw.csv'),str(HERE.parent/'industry_leader_source_native_20261116_v1/runtime/raw.csv'),str(HERE.parent/'earnings_event_volume_native_20261116_v1/runtime/raw.csv'),str(HERE.parent/'size_price_source_native_20261116_v1/runtime/Size/raw.csv'),str(HERE.parent/'size_price_source_native_20261116_v1/runtime/Price/raw.csv'),str(HERE.parent/'sales_yield_source_native_20261116_v1/runtime/analysis/raw.csv')]))
    real=[path for path in real if Path(path).is_file()]
    bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes_path=bundle.parent/'baseline.csv'
    extra={path:sha(path)for path in real+[str(bundle),str(axes_path)]};compared=[]
    def peers():
        for path in real:yield path,panel(path)
        axes=panel(axes_path)
        with np.load(bundle)as archive:
            for name in virtual:yield name,pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
    for name,frame in peers():
        if not frame.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_index'));continue
        frame=frame.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce');common=(raw.notna()&frame.notna()).sum(axis=1)
        corr=raw.corrwith(frame,axis=1,method='pearson').where(common>=30).dropna()
        if len(corr)<20:skipped.append(dict(peer=name,reason='fewer_than20dates_with30matchedstocks'));continue
        compared.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope='Available scoped cached peers,not allRegistry'));save(out/'additional_input_hashes.json',extra)
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    meta=registry.get(p['factor_id']).meta
    registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=p['factor_id']+'_'+HERE.name,universe='equity_us',source_url=p['source'],source_paper='DeBondtThaler1985Fig2viaPinnedMRreversal;fullpaperunread',formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required'],decay_horizon=meta['decay_horizon'],intended_use='SourceMediumRunReversalResearch',limitations=';'.join(p['source_differences']),developer='LocalVibeResearch',model_version=HERE.name))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok'
    coverage=bool((raw.notna()&labels.notna()).sum(axis=1).ge(50).all() and read(HERE/'input_verification.json')['metadata_error_issuers']==0);receipts=[];summaries={}
    if coverage:
        for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
            folder=out/'diagnostics'/split;folder.mkdir(parents=True);raw.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
            receipts.append(dict(split=split,result=result));save(out/'factor_receipts.json',receipts);assert result['status']=='ok';summaries[split]=read(folder/'analysis/ic_summary.json')
    gate=coverage and len(summaries)==3 and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if k=='all'else 12)for k,s in summaries.items())
    if not(gate and not duplicate):
        disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],reason='FrozenMediumRunReversal failsinput,predictiveordedupgate;no sign,lag,fallback,quintile,fieldorwindowrescue'));save(out/'sdm_disable.json',disabled);assert disabled['status']=='ok'
    save(HERE/'screen_results.json',dict(summaries=summaries,input_coverage_gate=coverage,predictive_gate=bool(gate),duplicate=duplicate,conditional_account_admission=bool(gate and not duplicate),actual_factor_analysis_calls=len(receipts),new_accounts=0,new_benches=0,goal_complete=False))
    print('MR_NATIVE_SCREEN',summaries,'coverage',coverage,'duplicate',duplicate,flush=True)

