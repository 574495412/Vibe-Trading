"""Pinned native beta input/Registry/FA;no independent account simulator."""
from datetime import datetime,timezone
from pathlib import Path
import json,os,shutil
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,sha,save
from backtest.loaders.monthly_vix_beta_inputs import monthly_vix_beta_inputs
from backtest.loaders.monthly_volatility_inputs import read_french_daily,session_returns
from backtest.loaders.cboe_vix import cboe_vix_session_inputs
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    p=read(HERE/'protocol.json');out=HERE/'runtime/analysis';out.mkdir(parents=True,exist_ok=False)
    for path,h in p['input_hashes'].items():assert sha(path)==h,path
    sources=read(HERE/'source_receipts.json')
    for r in sources:assert sha(r['path'])==r['sha256']
    assert sum(r['status']==200 for r in sources)==5 and sum(r['status']==403 for r in sources)==1
    assert all(r['result']['status']=='ok'for r in read(HERE/'native_document_receipts.json'))
    tests=read(HERE/'test_receipt.json');assert sha(HERE/'tests.log')==tests['log_sha256']
    for path,h in tests['source_hashes'].items():assert sha(path)==h,path
    owners=[ROOT/name for name in ['agent/backtest/loaders/monthly_vix_beta_inputs.py',
        'agent/backtest/loaders/monthly_vix_beta_inputs.md','agent/src/factors/zoo/core/equity_neg_vix_beta_20.py',
        'agent/tests/test_monthly_vix_beta_inputs.py','agent/tests/factors/test_core_registry.py',
        'agent/backtest/loaders/monthly_volatility_inputs.py','agent/backtest/loaders/cboe_vix.py',
        'agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py',
        'agent/src/tools/doc_reader_tool.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners+=list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'source_receipts.json',HERE/'test_receipt.json',HERE/'tests.log']
    hashes={str(path):sha(path)for path in owners};deps=dict(p['input_hashes']);deps.update({r['path']:r['sha256']for r in sources})
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=hashes,input_hashes=deps,new_scores_or_outcomes_seen=False))
    for path in owners:
        dest=HERE/'owner_sources'/path.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
    inp=p['inputs'];price=panel(inp['price']);blocked=panel(inp['nonordinary']);baseline=panel(inp['baseline']);labels=panel(inp['labels'])
    dates,codes=baseline.index,baseline.columns;assert len(dates)==42 and len(codes)==495
    assert dates.equals(labels.index)and codes.equals(labels.columns)and price.columns.equals(codes)
    returns,_=session_returns(price,market='XNYS')
    factors=read_french_daily(inp['french_daily'],expected_vintage='202609')[['Mkt-RF','RF']].reindex(price.index)
    source=next(r for r in read(inp['vix_receipts'])if r['path']==inp['vix']);assert source['status']==200 and sha(inp['vix'])==source['sha256']
    prepared=cboe_vix_session_inputs(Path(inp['vix']).read_bytes(),price.index,source_sha256=sha(inp['vix']))
    vix=prepared['data'];vix.to_csv(out/'vix.csv');factors.to_csv(out/'factors.csv');save(out/'vix_audit.json',prepared['audit'])
    args=dict(stock_returns=returns,blocked=blocked,factors=factors,vix=vix,decisions=dates,eligible=baseline.notna(),
        cash_dividends_included=False,french_release_model='prior_month_by_next_month_end_counterfactual')
    inputs=monthly_vix_beta_inputs(**args)
    for name in ['beta','market_beta','intercept','joint_observations','status','selection_eligible']:inputs[name].to_csv(out/(name+'.csv'))
    save(out/'windows.json',inputs['windows'])
    registry=Registry();factor=p['factor_id'];rp=dict(close=price.reindex(dates),lagged_vix_beta=inputs['beta'],selection_eligible=inputs['selection_eligible'])
    raw=registry.compute(factor,rp);raw.to_csv(out/'raw.csv');labels.to_csv(out/'labels.csv');save(HERE/'registry_metadata.json',registry.get(factor).meta)
    prefixes=[]
    for cutoff in [dates[0],dates[20],dates[-1]]:
        changed={k:v.copy()if isinstance(v,pd.DataFrame)else v for k,v in args.items()}
        changed['stock_returns'].loc[changed['stock_returns'].index>cutoff]=.01
        changed['blocked'].loc[changed['blocked'].index>cutoff]=True
        changed['factors'].loc[changed['factors'].index>cutoff]*=2
        changed['vix'].loc[changed['vix'].index>cutoff,'vix_close']*=3
        changed['vix']['vix_previous_close']=changed['vix'].vix_close.shift(1)
        future=monthly_vix_beta_inputs(**changed)
        limited=dict(args)
        for key in ['stock_returns','blocked','factors','vix']:limited[key]=args[key].loc[:cutoff]
        limited['decisions']=dates[dates<=cutoff];limited['eligible']=baseline.loc[:cutoff].notna()
        short=monthly_vix_beta_inputs(**limited)
        for name in ['beta','market_beta','intercept','joint_observations','status','selection_eligible']:
            pd.testing.assert_frame_equal(inputs[name].loc[:cutoff],future[name].loc[:cutoff],check_exact=True)
            pd.testing.assert_frame_equal(inputs[name].loc[:cutoff],short[name],check_exact=True)
        for result in [future,short]:
            value=registry.compute(factor,dict(close=rp['close'].loc[:cutoff],lagged_vix_beta=result['beta'].loc[:cutoff],selection_eligible=result['selection_eligible'].loc[:cutoff]))
            pd.testing.assert_frame_equal(raw.loc[:cutoff],value,check_exact=True)
        prefixes.append(dict(cutoff=str(cutoff.date()),actual_native_input_rebuilds=2,exact=True))
    catalog=read(inp['peer_catalog']);peers=sorted({r['peer']for k in ['compared','skipped']for r in catalog[k]})
    virtual=[name for name in peers if name.startswith('cached_Alpha158_model_input:')]
    real=[name for name in peers if not name.startswith('cached_Alpha158_model_input:')and Path(name).is_file()]
    derived=[name for name in peers if name not in virtual and name not in real]
    overnight=HERE.parent/'overnight_monthly_source_native_20261114_v1/runtime/analysis/raw.csv';real.append(str(overnight))
    bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes_path=bundle.parent/'baseline.csv'
    for path in real+[str(bundle),str(axes_path)]:deps[path]=sha(path)
    compared=[];skipped=[dict(peer=name,reason='previous_derived_peer_not_recomputed')for name in derived]
    def frames():
        for path in real:yield path,panel(path)
        axes=panel(axes_path)
        with np.load(bundle)as archive:
            for name in virtual:yield name,pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
    for name,frame in frames():
        if not frame.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_index'));continue
        frame=frame.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce');shared=(raw.notna()&frame.notna()).sum(axis=1)
        corr=raw.corrwith(frame,axis=1,method='pearson').where(shared>=30).dropna()
        if len(corr)<20:skipped.append(dict(peer=name,reason='fewer_than20dates_with30stocks'));continue
        compared.append(dict(peer=name,matched_dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope=p['dedup_gate']['scope']))
    save(out/'additional_input_hashes.json',deps)
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    meta=registry.get(factor).meta
    registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=factor+'_'+HERE.name,universe='equity_us',source_url=p['source'],source_paper='AngHodrickXingZhang2006viaOpenSourceAP',formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required']+meta['extras_required'],intended_use='Lagged price-only conditional VIXexposure monthlycharacteristic',limitations=';'.join(p['source_differences']),developer='LocalVibeResearch',model_version=HERE.name))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok'
    coverage=bool(raw.notna().sum(axis=1).ge(50).all());receipts=[];summaries={}
    if coverage:
        for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
            folder=out/'diagnostics'/split;folder.mkdir(parents=True);raw.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
            receipts.append(dict(split=split,result=result));save(out/'factor_receipts.json',receipts);assert result['status']=='ok',result
            summaries[split]=read(folder/'analysis/ic_summary.json')
    gate=coverage and len(summaries)==3 and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if name=='all'else 12)for name,s in summaries.items())
    if not(gate and not duplicate):
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],reason='Frozen negative lagged VIXbeta fails input,predictive or dedup gates;no sign,lag,window rescue'));save(out/'sdm_disable.json',result);assert result['status']=='ok'
    save(HERE/'screen_results.json',dict(summaries=summaries,input_coverage_gate=coverage,predictive_gate=bool(gate),duplicate=duplicate,conditional_account_admission=bool(gate and not duplicate),actual_factor_analysis_calls=len(receipts),raw_finite_cells=int(raw.notna().sum().sum()),known_by_decision={str(d.date()):int(raw.loc[d].notna().sum())for d in dates},prefix_checks=prefixes,historical_publication_certified=False,new_accounts=0,new_benches=0,goal_complete=False))
    for path,h in {**hashes,**deps}.items():assert sha(path)==h,path
    save(out/'completion.json',dict(status='complete',FA=len(receipts),accounts=0,benches=0,owner_and_source_hashes_unchanged=True))
    print('NATIVE_VIX_BETA_SCREEN',summaries,'coverage',coverage,'duplicate',duplicate,flush=True)


if __name__=='__main__':main()
