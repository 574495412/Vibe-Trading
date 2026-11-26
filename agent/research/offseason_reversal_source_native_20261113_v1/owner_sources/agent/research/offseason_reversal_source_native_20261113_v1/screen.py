"""Native input/Registry/FA study, without a portfolio/account simulator."""
import importlib.util
import os
import shutil
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import pandas as pd

from common import HERE,ROOT,read,sha,save
from backtest.loaders.momrev_inputs import momrev_monthly_inputs,offseason_monthly_inputs
from src.quantlib.offseason_reversal import offseason_components,negative_offseason_reversal
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    protocol=read(HERE/'protocol.json');assert not(HERE/'evidence_manifest.json').exists()
    assert shutil.disk_usage(HERE).free>=protocol['storage']['minimum_free_bytes']
    out=HERE/'runtime';out.mkdir(exist_ok=False)
    paths={k:ROOT/v for k,v in protocol['inputs'].items()};deps={str(p):sha(p)for p in paths.values()}
    for receipt in read(HERE/'source_receipts.json'):
        assert receipt['status']==200 and sha(receipt['path'])==receipt['sha256']
        deps[receipt['path']]=receipt['sha256']
    signal=Path(read(HERE/'source_metadata.json')['SignalDoc_path']);deps[str(signal)]=sha(signal)
    peer_catalog=read(paths['peer_catalog'])
    peers=sorted({r['peer']for name in ['compared','skipped']for r in peer_catalog[name]})
    real=[p for p in peers if not p.startswith('cached_Alpha158_model_input:')]
    virtual=[p for p in peers if p.startswith('cached_Alpha158_model_input:')]
    rd=HERE.parent/'intangible_source_native_20261113_v1/runtime/raw_rd_market_proxy.csv'
    real.append(str(rd))
    for p in real:deps[p]=sha(p)
    feature_root=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features'
    bundle=feature_root/'features.npz';axes_file=feature_root/'baseline.csv'
    deps[str(bundle)]=sha(bundle);deps[str(axes_file)]=sha(axes_file)
    owners=[ROOT/f for f in ['agent/backtest/loaders/momrev_inputs.py','agent/src/quantlib/offseason_reversal.py',
        'agent/src/factors/zoo/core/offseason_reversal_2_5y.py','agent/src/factors/registry.py',
        'agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py',
        'agent/tests/test_offseason_reversal.py','agent/tests/factors/test_core_registry.py']]
    owners+=list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'source_metadata.json',HERE/'owner_before/momrev_inputs.py']
    hashes={str(p):sha(p)for p in owners}
    for p in owners:
        target=HERE/'owner_sources'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=hashes,
        input_hashes=deps,new_financial_outcomes_observed=False))
    price=panel(paths['price']);blocked=panel(paths['nonordinary']);baseline=panel(paths['baseline']);labels=panel(paths['labels'])
    dates,codes=baseline.index,baseline.columns
    assert len(dates)==42 and len(codes)==495 and dates.equals(labels.index)and codes.equals(labels.columns)
    assert codes.equals(price.columns)and codes.equals(blocked.columns)
    eligible=baseline.notna();inputs=offseason_monthly_inputs(price,blocked,dates,eligible)
    for name,frame in inputs['panel'].items():frame.to_csv(out/(name+'.csv'))
    for name in ['monthly_close','monthly_return','monthly_events','identity_clear']:inputs[name].to_csv(out/(name+'.csv'))
    # Byte-exact old owner is used only to reconcile pre-existing input behavior.
    spec=importlib.util.spec_from_file_location('old_native_momrev_owner',HERE/'owner_before/momrev_inputs.py')
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    a=old.momrev_monthly_inputs(price,blocked,dates,eligible);b=momrev_monthly_inputs(price,blocked,dates,eligible)
    for name in a:
        if isinstance(a[name],dict):
            for k in a[name]:pd.testing.assert_frame_equal(a[name][k],b[name][k],check_exact=True)
        else:pd.testing.assert_frame_equal(a[name],b[name],check_exact=True)
    save(out/'old_native_input_parity.json',dict(all_existing_keys_exact=True,old_owner_sha256=sha(HERE/'owner_before/momrev_inputs.py'),
                                               new_extra_key='monthly_events',old_signal_and_windows_unchanged=True))
    registry=Registry();full=registry.compute(protocol['factor_id'],inputs['panel']);raw=full.reindex(dates)
    raw.to_csv(out/'raw_offseason_reversal.csv')
    if(HERE/'preflight_causality_failure.json').exists():
        assert sha(out/'raw_offseason_reversal.csv')==read(HERE/'preflight_causality_failure.json')['old_raw_score_sha256']
    direct=negative_offseason_reversal(inputs['panel'])
    pd.testing.assert_frame_equal(full,direct.where(inputs['panel']['offseason_monthly_return'].notna()),check_exact=True)
    counts=offseason_components(inputs['panel']['offseason_monthly_return'])['available_lag_count'].reindex(dates)
    counts.to_csv(out/'available_lag_count.csv')
    save(HERE/'registry_metadata.json',registry.get(protocol['factor_id']).meta)
    prefix_checks=[]
    for cutoff in [dates[0],dates[20],dates[-1]]:
        changed=price.copy();changed.loc[changed.index>cutoff]*=3.
        changed_events=blocked.copy();changed_events.loc[changed_events.index>cutoff]=True
        perturbed=offseason_monthly_inputs(changed,changed_events,dates,eligible)
        later=negative_offseason_reversal(perturbed['panel'])
        before_dates=dates[dates<=cutoff]
        truncated=offseason_monthly_inputs(price.loc[:cutoff],blocked.loc[:cutoff],before_dates,eligible.loc[before_dates])
        earlier=negative_offseason_reversal(truncated['panel'])
        for name,frame in inputs['panel'].items():
            pd.testing.assert_frame_equal(frame.loc[:cutoff],perturbed['panel'][name].loc[:cutoff],check_exact=True)
            pd.testing.assert_frame_equal(frame.loc[:cutoff],truncated['panel'][name],check_exact=True)
        pd.testing.assert_frame_equal(direct.loc[:cutoff],later.loc[:cutoff],check_exact=True)
        pd.testing.assert_frame_equal(direct.loc[:cutoff],earlier,check_exact=True)
        prefix_checks.append(dict(cutoff=str(cutoff.date()),real_native_input_rebuilds=2,exact=True,
                                 scope='Nativeinputandformula prefixes;primaryscoresstillcomputedthroughRegistry'))
    compared=[];skipped=[]
    def peer_frames():
        for p in real:yield p,panel(p)
        axes=panel(axes_file)
        with np.load(bundle)as features:
            for view in virtual:yield view,pd.DataFrame(features[view.split(':',1)[1]],index=axes.index,columns=axes.columns)
        yield 'existing_three_year_same_calendar_month_momentum',registry.compute('core_same_calendar_month_momentum',dict(close=price)).reindex(dates)
        yield 'existing_MomRev_continuous_old24month_return',b['panel']['momrev_old_momentum']
    for name,frame in peer_frames():
        if not frame.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_index'));continue
        frame=frame.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce')
        shared=(raw.notna()&frame.notna()).sum(axis=1)
        corr=raw.corrwith(frame,axis=1,method='pearson').where(shared>=30).dropna()
        if len(corr)<20:skipped.append(dict(peer=name,reason='fewer_than20dates_with30stocks'));continue
        compared.append(dict(peer=name,matched_dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,before_any_accounts=True,
                                       scope='Available cachedpeers/inputviews plus explicitseasonal/MomRevcontinuouscontrols,not allRegistry'))
    store=out/'sdm';store.mkdir()
    os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),
                      VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    meta=registry.get(protocol['factor_id']).meta
    registration=__import__('json').loads(SdmRegisterTool().execute(artifact_type='factor',name=protocol['factor_id']+'_'+HERE.name,
        universe='equity_us',source_url=protocol['source'],source_paper='OpenSourceAP Heston-Sadka nonannual years2-5 return characteristic',
        formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required']+meta['extras_required'],
        intended_use='Historical price-only monthly predictive research',limitations=';'.join(protocol['source_differences']),
        developer='LocalVibeResearch',model_version=HERE.name))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok'
    summaries={};receipts=[]
    coverage=bool(raw.notna().sum(axis=1).ge(50).all())
    if coverage:
        for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
            dest=out/'diagnostics'/split;dest.mkdir(parents=True)
            raw.loc[subset].to_csv(dest/'factor.csv');labels.loc[subset].to_csv(dest/'returns.csv')
            result=__import__('json').loads(FactorAnalysisTool().execute(factor_csv=str(dest/'factor.csv'),return_csv=str(dest/'returns.csv'),
                output_dir=str(dest/'analysis'),n_groups=5))
            receipts.append(dict(split=split,result=result));save(out/'factor_receipts.json',receipts)
            assert result['status']=='ok',result
            summaries[split]=read(dest/'analysis/ic_summary.json')
    gate=coverage and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55
                         and s['ic_count']>=(24 if name=='all'else 12)for name,s in summaries.items())
    disabled=__import__('json').loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],
        reason='Frozen research factor;no funded-account or production approval'))
    save(out/'sdm_disable.json',disabled);assert disabled['status']=='ok'
    save(HERE/'screen_results.json',dict(summaries=summaries,input_coverage_gate=coverage,monthly_gate=bool(gate),
        duplicate=duplicate,conditional_account_admission=bool(gate and not duplicate),actual_factor_analysis_calls=len(receipts),
        raw_finite_cells=int(raw.notna().sum().sum()),known_by_decision={str(d.date()):int(raw.loc[d].notna().sum())for d in dates},
        lag_support_by_decision={str(d.date()):dict(min=int(counts.loc[d,raw.loc[d].notna()].min()),max=int(counts.loc[d,raw.loc[d].notna()].max()))for d in dates},
        prefix_checks=prefix_checks,accounts=0,benches=0,goal_complete=False))
    for p,h in {**hashes,**deps}.items():assert sha(p)==h,p
    save(out/'completion.json',dict(status='complete',FA=len(receipts),accounts=0,benches=0,owner_and_source_hashes_unchanged=True))
    print('SCREEN',summaries,'coverage',coverage,'duplicate',duplicate,flush=True)


if __name__=='__main__':main()
