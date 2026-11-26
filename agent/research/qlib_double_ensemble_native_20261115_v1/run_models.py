"""Native matured-label model chain. Statistical fits never own account returns."""
from pathlib import Path
from datetime import datetime,timezone
from dataclasses import asdict
import hashlib,json,os,shutil,sqlite3,traceback,zlib
import numpy as np
import pandas as pd
from src.quantlib.factor_learning import monthly_model_scores
from src.quantlib.source_xgboost import source_zscore_labels
from src.quantlib.source_double_ensemble import SourceDoubleEnsemble,PARAMETERS
from src.quantlib.annual_forest import array_digest
from src.tools.factor_analysis_tool import FactorAnalysisTool
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
    p=read(HERE/'protocol.json');assert '25 passed'in(HERE/'tests.log').read_text()
    for name,h in p['inputs'].items():assert sha(name)==h,name
    assert PARAMETERS==p['tree_parameters']
    import lightgbm as lgb
    assert lgb.__version__=='4.6.0'
    for name,h in read(HERE/'dependency_preflight.json')['files'].items():assert sha(name)==h,name
    source=Path(p['features_path']);metadata=read(source/'metadata.json');base=panel(source/'baseline.csv');labels=panel(source/'labels.csv');ends=pd.to_datetime(panel(source/'label_ends.csv').iloc[:,0])
    dates=pd.DatetimeIndex(metadata['evaluations']);archive=np.load(source/'features.npz',allow_pickle=False)
    features={n:pd.DataFrame(archive[n],index=base.index,columns=base.columns)for n in metadata['feature_names']}
    assert len(features)==158 and not features['VWAP0'].notna().any().any()and len(dates)==42
    peers=read(HERE.parent/'qlib_xgboost_source_native_20261113_v1/prediction_freeze.json')['peer_files']
    peers=sorted(set(peers+[str(HERE.parent/x)for x in ['qlib_xgboost_source_native_20261113_v1/runtime/models/scores.csv','qlib_ridge_wide_native_20261113_v1/runtime/models/scores.csv','cs_spread_source_native_20261115_v1/runtime/raw.csv','dollar_volume_source_native_20261115_v1/runtime_v3/raw.csv']if(HERE.parent/x).is_file()]))
    price_path=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv'
    owners=[ROOT/x for x in ['agent/src/quantlib/source_double_ensemble.py','agent/src/quantlib/vendor_qlib_double_ensemble.py','agent/src/quantlib/vendor_qlib_double_ensemble_LICENSE','agent/src/quantlib/vendor_qlib_double_ensemble_NOTICE','agent/src/quantlib/factor_learning.py','agent/src/quantlib/source_xgboost.py','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py','agent/src/tools/sdm_register_tool.py','agent/tests/test_source_double_ensemble.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners += [HERE/'run_models.py',HERE/'tests.log',HERE/'vendor_build_receipt.json',HERE/'protocol.json',price_path]+[Path(x)for x in peers]
    frozen={str(x):sha(x)for x in owners}
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_stock_predictions=True,owner_and_peer_hashes=frozen,peer_files=peers,source_input_hashes=p['inputs']))
    out=HERE/'runtime';out.mkdir(exist_ok=False);models=out/'models';models.mkdir()
    # Prove these cached model labels are price-only before any stock fit.
    price=panel(price_path);count=0;session_counts=[]
    for day in base.index:
        end=ends.loc[day];valid=labels.loc[day].notna();expected=price.loc[end]/price.loc[day]-1
        np.testing.assert_allclose(labels.loc[day,valid],expected.loc[valid],atol=1e-10,rtol=1e-12)
        count+=int(valid.sum());session_counts.append(int(price.index.get_loc(end)-price.index.get_loc(day)))
    corrected=panel(HERE.parent/'dollar_volume_source_native_20261115_v1/runtime_price_labels_v1/labels.csv')
    common=labels.reindex(dates).notna()&corrected.notna();np.testing.assert_allclose(labels.reindex(dates).where(common),corrected.where(common),atol=1e-10,rtol=1e-12,equal_nan=True)
    save(out/'label_basis_verification.json',dict(price_cells_checked=count,minimum_sessions=min(session_counts),maximum_sessions=max(session_counts),matches_independently_corrected_labels_on_common_cells=True,common_evaluation_cells=int(common.sum().sum()),known_missing_labels_not_filled=True))
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    st=get_store();assert st.db_path.resolve()==(store/'strategy_store.db').resolve()
    registration=json.loads(SdmRegisterTool().execute(artifact_type='strategy',name=HERE.name,universe='equity_us',source_url='https://github.com/microsoft/qlib/blob/'+p['source_commit']+'/qlib/contrib/model/double_ensemble.py',signal_definition=p['method'],intended_use='Predictive research before conditional native funded accounts',limitations=';'.join(p['explicit_adaptations'])))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok';aid=registration['artifact']['id']
    target=source_zscore_labels(labels,base.notna());target.to_csv(models/'normalized_labels.csv')
    kwargs=dict(evaluation_dates=dates,window=24,validation_months=6,minimum_train_months=12,minimum_rows=100,unranked_features=list(features),rank_labels=False)
    backend=SourceDoubleEnsemble(list(features));records=[];predictions={};fits=[0]
    def callback(x,y,v,z,live):
        assert shutil.disk_usage(HERE).free>=1024**3
        day=dates[fits[0]];predicted=backend(x,y,v,z,live);stamp=str(day.date());paths=[]
        for i,model in enumerate(backend.model.ensemble):
            path=models/f'{stamp}.sub{i}.lgb.z';path.write_bytes(zlib.compress(model.model_to_string().encode(),9));paths.append(dict(path=str(path),sha256=sha(path)))
        np.savez_compressed(models/(stamp+'.live.npz'),values=live,prediction=predicted)
        np.savez_compressed(models/(stamp+'.weights.npz'),**{str(i):w for i,w in enumerate(backend.weight_arrays)})
        row=dict(decision=stamp,model_paths=paths,**backend.last_record);records.append(row);save(models/'fit_records.json',records)
        fits[0]+=1;predictions[day]=predicted.copy();print('DOUBLE_ENSEMBLE_NATIVE',stamp,'trees',row['tree_counts'],'range',row['prediction_range'],flush=True)
        return predicted
    try:
        result=monthly_model_scores(features,base,target,ends,callback,**kwargs)
        assert len(records)==42 and all(r['fitted']for r in result['records'])
        scores=result['scores'];scores.to_csv(models/'scores.csv');save(models/'training_partitions.json',result['records'])
        # Audit exact native train/validation/live arrays across all primary
        # folds under real future perturbations and truncated histories.
        by_day={pd.Timestamp(r['decision']):r for r in records};replay_inputs={};audited=0
        for anchor in [dates[0],dates[21],dates[-1]]:
            subset=dates[dates<=anchor];changed={k:f.copy()for k,f in features.items()}
            for f in changed.values():f.loc[f.index>anchor]*=-17
            altered=labels.copy();altered.loc[ends>anchor]*=-13
            for mode in ['future','prefix']:
                index=[0]
                def check(x,y,v,z,live):
                    nonlocal audited
                    day=subset[index[0]];index[0]+=1
                    for key,a in zip(['train_x','train_y','valid_x','valid_y','live_x'],[x,y,v,z,live]):assert array_digest(a)==by_day[day][key+'_sha256'],(day,mode,key)
                    audited+=1
                    if day==anchor:replay_inputs[day]=(x.copy(),y.copy(),v.copy(),z.copy(),live.copy())
                    return predictions[day]
                if mode=='future':checked=monthly_model_scores(changed,base,source_zscore_labels(altered,base.notna()),ends,check,**{**kwargs,'evaluation_dates':subset})
                else:
                    short=altered.loc[:anchor].copy();short.loc[ends.loc[:anchor]>anchor]=np.nan
                    checked=monthly_model_scores({k:f.loc[:anchor]for k,f in features.items()},base.loc[:anchor],source_zscore_labels(short,base.loc[:anchor].notna()),ends.loc[:anchor],check,**{**kwargs,'evaluation_dates':subset})
                pd.testing.assert_frame_equal(checked['scores'],scores.loc[subset],check_exact=True)
        assert audited==130;replays=[]
        for day,data in replay_inputs.items():
            replay=SourceDoubleEnsemble(list(features));np.testing.assert_array_equal(replay(*data),predictions[day]);replays.append(dict(decision=str(day.date()),exact_predictions=True,**replay.last_record))
        save(models/'causal_verification.json',dict(native_fold_constructions=audited,primary_models_covered=42,additional_real_refits=3,replays=replays,future_and_prefix_exact=True))
        compared=[];skipped=[]
        candidates=[('baseline',base.reindex(dates))]+[('model_input:'+k,f.reindex(dates))for k,f in features.items()]+[(name,panel(name).reindex(index=dates,columns=base.columns))for name in peers]
        for name,frame in candidates:
            if not frame.index.is_unique:skipped.append(name);continue
            common=(scores.notna()&frame.notna()).sum(axis=1);corr=scores.corrwith(frame,axis=1,method='pearson').where(common>=30).dropna()
            if len(corr)<20:skipped.append(name);continue
            compared.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
        compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
        save(models/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope='Frozen cached peers and inputs,not allRegistry'))
        receipts=[];summaries={}
        for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
            for name,frame in [('model',scores),('same_mask_baseline',base.reindex(dates).where(scores.notna()))]:
                folder=models/'diagnostics'/split/name;folder.mkdir(parents=True);frame.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
                r=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5));receipts.append(dict(split=split,name=name,result=r));save(models/'factor_receipts.json',receipts);assert r['status']=='ok',r
                if name=='model':summaries[split]=read(folder/'analysis/ic_summary.json')
        passed=not duplicate and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 for s in summaries.values())
        save(HERE/'results.json',dict(status='predictive_pass_accounts_pending'if passed else'predictive_rejection',summaries=summaries,duplicate=duplicate,conditional_account_admission=bool(passed),actual_primary_models=42,additional_audit_refits=3,actual_factor_analysis_calls=6,actual_account_attempts=0,actual_benches=0,independent_OOS=False,goal_complete=False))
        print('DOUBLE_ENSEMBLE_PREDICTIVE_RESULT',summaries,'passed',passed,flush=True)
    except Exception as error:
        save(models/'failure.json',dict(error=str(error),traceback=traceback.format_exc(),completed_primary_fits=len(records),actual_factor_analysis_calls=len(read(models/'factor_receipts.json'))if(models/'factor_receipts.json').exists()else 0,full_window_economics='UNKNOWN',no_fallback_or_retuning=True,goal_complete=False))
        raise
    finally:
        disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=aid,reason='Frozen predictive research only;retain rejection/UNKNOWN;no deployment or source-parameter rescue'));save(out/'sdm_disable.json',disabled);assert disabled['status']=='ok'
        save(out/'bench_readback.json',[asdict(b)for b in st.get_bench_history(aid)])
        for name,h in frozen.items():assert sha(name)==h,name
        for name,h in p['inputs'].items():assert sha(name)==h,name
if __name__=='__main__':main()
