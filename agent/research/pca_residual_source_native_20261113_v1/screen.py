"""42native PCA fits,Registry and3real factor_analysis calls;no account simulation."""
from datetime import datetime,timezone
from pathlib import Path
import os
import shutil
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha
from backtest.loaders.pca_residual_inputs import pca_residual_window
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    protocol=read(HERE/'protocol.json')
    assert not (HERE/'evidence_manifest.json').exists()
    assert shutil.disk_usage(HERE).free>=protocol['storage']['minimum_free_bytes']
    out=HERE/'runtime';out.mkdir(exist_ok=False);(out/'models').mkdir()
    paths={key:ROOT/value for key,value in protocol['inputs'].items()}
    deps={str(p):sha(p) for p in paths.values()}
    for receipt in read(HERE/'source_receipts.json')+[read(HERE/'embedded_receipt.json')]:
        assert receipt['status']==200 and sha(receipt['path'])==receipt['sha256']
        deps[receipt['path']]=receipt['sha256']
    price=panel(paths['price']);blocked=panel(paths['nonordinary']);baseline=panel(paths['baseline']);labels=panel(paths['labels'])
    dates,codes=baseline.index,baseline.columns
    # The inherited model-label cache also contains26earlier training months.
    # Keep the original42evaluation decisions;do not alter their stock labels.
    labels=labels.reindex(index=dates,columns=codes)
    assert len(dates)==42 and len(codes)==495 and dates.equals(labels.index) and codes.equals(labels.columns)
    assert codes.equals(price.columns) and codes.equals(blocked.columns)
    prepared=read(paths['prepared'])['markets']['US'];nominal=pd.DataFrame(np.nan,index=dates,columns=codes)
    sources=yaml.safe_load(Path(prepared['bridge']).read_text())['sources']
    deps[str(prepared['bridge'])]=sha(prepared['bridge'])
    for source in sources:
        if source['symbol'] not in codes:continue
        raw=panel(source['path']);nominal[source['symbol']]=raw.close.reindex(dates)
        deps[source['path']]=sha(source['path'])
    peers_source=HERE.parent/'lead_lag_source_native_20261113_v1/runtime/deduplication.json'
    peer_catalog=read(peers_source);peer_paths=sorted({r['peer'] for k in ['compared','skipped'] for r in peer_catalog[k]})
    deps[str(peers_source)]=sha(peers_source)
    real_peers=[p for p in peer_paths if not p.startswith('cached_Alpha158_model_input:')]
    virtual_peers=[p for p in peer_paths if p.startswith('cached_Alpha158_model_input:')]
    for p in real_peers:deps[p]=sha(p)
    feature_root=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features'
    feature_bundle=feature_root/'features.npz';feature_axes=feature_root/'baseline.csv'
    deps[str(feature_bundle)]=sha(feature_bundle);deps[str(feature_axes)]=sha(feature_axes)
    owners=[ROOT/p for p in ['agent/src/quantlib/neutralization.py','agent/backtest/loaders/pca_residual_inputs.py',
        'agent/src/factors/zoo/core/pca_price_residual_reversal.py','agent/src/factors/registry.py',
        'agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py',
        'agent/tests/test_pca_price_residual.py','agent/tests/factors/test_core_registry.py',
        'agent/tests/quantlib/test_neutralization.py','agent/src/tools/quantlib_tool.py']]
    owners+=list(HERE.glob('*.py'))+[HERE/'protocol.json']
    hashes={str(p):sha(p) for p in owners}
    for p in owners:
        target=HERE/'owner_sources'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),hashes=hashes,
        inputs=deps,source_pure_audit_only=True,financial_diagnostics_observed=False))
    raw=pd.DataFrame(np.nan,index=dates,columns=codes);lineage=[]
    for n,day in enumerate(dates):
        selected,result=pca_residual_window(price,blocked,baseline.loc[day].notna(),nominal.loc[day],as_of=day)
        file=out/'models'/f'{n:02d}_{day.date()}.npz'
        np.savez_compressed(file,prices=selected.to_numpy(),centered=result.centered_log_prices,
            residuals=result.residuals,factors=result.factors,loadings=result.loadings,coefficients=result.coefficients,
            zscores=result.zscores,explained_variance_ratio=result.explained_variance_ratio)
        raw.loc[day,result.zscores.index]=-result.zscores
        lineage.append(dict(number=n,date=str(day.date()),symbols=list(selected),start=str(selected.index[0].date()),
            end=str(selected.index[-1].date()),rows=len(selected),fit_stocks=len(selected.columns),
            price_array_sha256=__import__('hashlib').sha256(np.ascontiguousarray(selected.to_numpy()).tobytes()).hexdigest(),
            model_file=str(file),model_sha256=sha(file),explained_variance_ratio=result.explained_variance_ratio.tolist()))
        save(out/'model_lineage.json',lineage)
        print('FIT',n,str(day.date()),len(selected.columns),flush=True)
    registry=Registry();computed=registry.compute(protocol['factor_id'],dict(close=price.reindex(dates),pca_price_residual_zscore=-raw))
    pd.testing.assert_frame_equal(raw,computed,check_exact=True)
    raw.to_csv(out/'raw_pca_residual_reversal.csv');nominal.to_csv(out/'nominal_decision_close.csv')
    save(HERE/'registry_metadata.json',registry.get(protocol['factor_id']).meta)
    # Existing peers are diagnostic panels,not fitted account simulators.
    compared=[];skipped=[]
    def peer_frames():
        for path in real_peers:yield path,panel(path)
        axes=panel(feature_axes)
        with np.load(feature_bundle) as features:
            for name in virtual_peers:
                field=name.split(':',1)[1]
                yield name,pd.DataFrame(features[field],index=axes.index,columns=axes.columns)
    for path,frame in peer_frames():
        if not frame.index.is_unique:skipped.append(dict(peer=path,reason='duplicate_index'));continue
        frame=frame.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce')
        shared=(raw.notna()&frame.notna()).sum(axis=1)
        corr=raw.corrwith(frame,axis=1,method='pearson').where(shared>=30).dropna()
        if len(corr)<20:skipped.append(dict(peer=path,reason='fewer_than20dates_with30sharedstocks'));continue
        compared.append(dict(peer=path,matched_dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda x:-x['mean_abs_pearson']);duplicate=any(x['mean_abs_pearson']>.99 for x in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope='available cached panels only;not every registered factor',before_any_accounts=True))
    # Store the extracted factor in an isolated native SDM store;do not attach
    # predictive IC rows as funded account benches.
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
        universe='equity_us',source_url=protocol['source'],source_paper='QuantConnect PCA log-price residual educational example',
        formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required']+meta['extras_required'],
        intended_use='Historical predictive research only',limitations=';'.join(protocol['local_adaptations']),
        developer='Local Vibe research',model_version=HERE.name))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok'
    receipts=[];summaries={}
    for name,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
        dest=out/'diagnostics'/name;dest.mkdir(parents=True)
        raw.loc[subset].to_csv(dest/'factor.csv');labels.loc[subset].to_csv(dest/'returns.csv')
        result=__import__('json').loads(FactorAnalysisTool().execute(factor_csv=str(dest/'factor.csv'),return_csv=str(dest/'returns.csv'),
            output_dir=str(dest/'analysis'),n_groups=5))
        receipts.append(dict(split=name,result=result));save(out/'factor_receipts.json',receipts)
        assert result.get('status')=='ok',result
        summaries[name]=read(dest/'analysis/ic_summary.json')
    gate=all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55
             and s['ic_count']>=(24 if name=='all' else 12) for name,s in summaries.items())
    disable=__import__('json').loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],
        reason='Frozen predictive study;no account or production admission'))
    save(out/'sdm_disable.json',disable);assert disable['status']=='ok'
    save(HERE/'screen_results.json',dict(summaries=summaries,monthly_gate_passed=gate,shared_support_duplicate=duplicate,
        native_models=42,actual_factor_analysis_calls=3,raw_finite_cells=int(raw.notna().sum().sum()),
        known_stocks_by_decision={str(d.date()):int(raw.loc[d].notna().sum()) for d in dates},
        accounts=0,benches=0,conditional_account_admission=gate and not duplicate,independent_oos=False,goal_complete=False))
    assert all(sha(p)==d for p,d in {**deps,**hashes}.items()),'Input/owner drift'
    save(out/'completion.json',dict(status='complete',models=42,factor_analysis_calls=3,accounts=0,benches=0,source_drift=False))
    print('SCREEN_DONE',summaries,'monthlygate',gate,'duplicate',duplicate,flush=True)


if __name__=='__main__':main()
