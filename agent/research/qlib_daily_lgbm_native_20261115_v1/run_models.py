"""Native daily-observation/source-LGBM forecast research, never account returns."""
from pathlib import Path
from datetime import datetime,timezone
from dataclasses import asdict
import json,hashlib,os,shutil,time,traceback,zlib
import numpy as np
import pandas as pd
from src.quantlib.session_factor_learning import session_model_scores
from src.quantlib.source_daily_lgbm import SourceDailyLGBM,PARAMETERS
from src.quantlib.source_xgboost import source_zscore_labels
from src.tools.factor_analysis_tool import FactorAnalysisTool
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
    p=read(HERE/'protocol.json');prepared=read(HERE/'daily_inputs_prepared.json')
    assert '27 passed'in(HERE/'tests_model.log').read_text()
    assert {k:v for k,v in p['statistical_model'].items()if k not in ['num_boost_round','early_stopping_rounds']}==PARAMETERS
    for name,h in prepared['outputs'].items():assert sha(name)==h,name
    for name,h in read(HERE/'daily_input_implementation_freeze.json')['owners'].items():assert sha(name)==h,name
    source=HERE/'runtime/daily_inputs';meta=read(source/'metadata.json');index=pd.DatetimeIndex(meta['dates']);codes=pd.Index(meta['symbols']);names=meta['feature_names']
    bank=np.load(source/'features.npy',mmap_mode='r');eligible=panel(source/'eligible.csv');labels=panel(source/'labels.csv');ends=pd.to_datetime(panel(source/'label_end.csv').iloc[:,0]);baseline=panel(source/'baseline_monthly_carried.csv')
    assert bank.shape==tuple(meta['shape'])and bank.dtype==np.float32
    dates=index[(index>=pd.Timestamp('2023-03-31'))&(index<pd.Timestamp('2026-09-30'))]
    refits=pd.DatetimeIndex(read(HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/metadata.json')['evaluations']);assert len(refits)==42 and refits.isin(dates).all()
    owners=[ROOT/name for name in ['agent/src/quantlib/source_daily_lgbm.py','agent/src/quantlib/session_factor_learning.py','agent/src/quantlib/source_xgboost.py','agent/src/tools/factor_analysis_tool.py','agent/src/factors/factor_analysis_core.py','agent/tests/test_source_daily_lgbm.py','agent/tests/test_session_factor_learning.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners += [HERE/'run_models.py',HERE/'tests_model.log',HERE/'protocol.json']
    frozen={str(x):sha(x)for x in owners}
    save(HERE/'prediction_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_first_daily_model_fit=True,owners=frozen,daily_inputs=prepared['outputs'],evaluation_dates=[str(d.date())for d in dates],refit_dates=[str(d.date())for d in refits],last_unknown_label_scope='Featurebank endsSep29 so lastone row lacks future endpoint;full sourcepriceSep29/Sep30 lasttwo source rows unknown',new_account_attempts=0))
    out=HERE/'runtime/models';out.mkdir(exist_ok=False);store=HERE/'runtime/sdm';store.mkdir()
    os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(HERE/'runtime'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    st=get_store();assert st.db_path.resolve()==(store/'strategy_store.db').resolve()
    registration=json.loads(SdmRegisterTool().execute(artifact_type='strategy',name=HERE.name,universe='equity_us',source_url='https://github.com/microsoft/qlib/blob/'+p['source_commit']+'/examples/benchmarks/LightGBM/workflow_config_lightgbm_Alpha158.yaml',signal_definition=p['hypothesis'],intended_use='Source daily-sample predictive research before native funded strategy admission',limitations=';'.join(p['known_differences'])))
    save(HERE/'runtime/sdm_registration.json',registration);assert registration['status']=='ok';aid=registration['artifact']['id']
    target=source_zscore_labels(labels,eligible);target.to_csv(out/'normalized_labels.csv')
    count=[0];records=[];models={}
    def fit(x,y,v,z):
        if shutil.disk_usage(HERE).free<p['resources']['minimum_free_bytes']:raise RuntimeError('Frozen disk floor reached')
        day=refits[count[0]];stamp=str(day.date());start=time.monotonic()
        save(out/'current_fit.json',dict(decision=stamp,status='fitting',training_rows=len(y),validation_rows=len(z),started_at=datetime.now(timezone.utc).isoformat()))
        print('START_NATIVE_DAILY_FIT',stamp,len(y),len(z),flush=True)
        model=SourceDailyLGBM(names).fit(x,y,v,z);path=out/(stamp+'.model.z');path.write_bytes(zlib.compress(model.model.model_to_string().encode(),9))
        row=dict(decision=stamp,model_path=str(path),model_sha256=sha(path),elapsed_seconds=time.monotonic()-start,**model.record);records.append(row);save(out/'fit_records.json',records);models[stamp]=model;count[0]+=1
        save(out/'current_fit.json',dict(decision=stamp,status='fit_completed',training_rows=len(y),validation_rows=len(z),completed_at=datetime.now(timezone.utc).isoformat()))
        print('DONE_NATIVE_DAILY_FIT',stamp,'trees',row['saved_trees'],'seconds',round(row['elapsed_seconds'],2),flush=True)
        return model
    try:
        result=session_model_scores(bank,index,codes,names,eligible,target,ends,fit,evaluation_dates=dates,refit_dates=refits)
        assert len(records)==42 and len(result['fit_records'])==42 and len(result['daily_records'])==len(dates)
        scores=result['scores'];scores.to_csv(out/'scores.csv');save(out/'native_fit_partitions.json',result['fit_records']);save(out/'native_daily_records.json',result['daily_records'])
        # Original independent source-horizon baseline on the identical daily
        # date/asset mask; daily observations are never relabeled monthly.
        receipts=[];summaries={};halves=[('all',dates),('first_half',dates[:len(dates)//2]),('second_half',dates[len(dates)//2:])]
        for split,subset in halves:
            for name,frame in [('model',scores),('same_mask_carried_baseline',baseline.reindex(dates).where(scores.notna()))]:
                folder=out/'diagnostics'/split/name;folder.mkdir(parents=True);frame.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
                r=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5));receipts.append(dict(split=split,name=name,result=r));save(out/'factor_receipts.json',receipts);assert r['status']=='ok',r
                if name=='model':summaries[split]=read(folder/'analysis/ic_summary.json')
        passed=all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 for s in summaries.values())
        save(HERE/'results.json',dict(status='predictive_pass_dedup_and_accounts_pending'if passed else'predictive_rejection',summaries=summaries,primary_model_fits=42,daily_predictions=len(dates),actual_factor_analysis_calls=6,predictive_gate=bool(passed),conditional_account_admission=False,dedup_pending=bool(passed),actual_accounts=0,actual_benches=0,goal_complete=False,independent_OOS=False))
        print('DAILY_NATIVE_PREDICTIVE_RESULT',summaries,'passed',passed,flush=True)
    except Exception as error:
        save(out/'failure.json',dict(error=str(error),traceback=traceback.format_exc(),completed_model_fits=len(records),actual_factor_analysis_calls=len(read(out/'factor_receipts.json'))if(out/'factor_receipts.json').exists()else 0,full_window_account_result='UNKNOWN',no_fallback_or_retuning=True,goal_complete=False))
        raise
    finally:
        disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=aid,reason='Daily-source predictive research only;retain rejection/UNKNOWN,full native account chain required before return claim'));save(HERE/'runtime/sdm_disable.json',disabled);assert disabled['status']=='ok'
        save(HERE/'runtime/bench_readback.json',[asdict(b)for b in st.get_bench_history(aid)])
        for name,h in frozen.items():assert sha(name)==h,name
        for name,h in prepared['outputs'].items():assert sha(name)==h,name
if __name__=='__main__':main()
