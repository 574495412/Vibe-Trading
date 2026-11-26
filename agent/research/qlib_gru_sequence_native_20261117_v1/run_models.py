"""Native frozen sequence forecasts/FA; conditional accounts require admission."""
from pathlib import Path
from datetime import datetime,timezone
from dataclasses import asdict
import hashlib,json,os,shutil,sys,time,traceback
import numpy as np
import pandas as pd
from freeze import HERE,ROOT,read,save,sha


def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def atomic(p,x):
    q=p.with_suffix(p.suffix+'.tmp');save(q,x);q.replace(p)


def main():
    p=read(HERE/'protocol.json');freeze=read(HERE/'implementation_freeze.json')
    assert not(HERE/'runtime').exists()
    for group in ['files','source_files','input_files','dependency_files']:
        for path,h in freeze[group].items():assert sha(path)==h,path
    for path,h in p['original14financial_files_exact'].items():assert sha(path)==h,path
    sys.path.append('/Users/chrise/.cache/lol-agent/feature-venv311/lib/python3.11/site-packages')
    from src.quantlib.source_gru import SourceGRU,FEATURES,PARAMETERS
    from src.quantlib.session_sequence_learning import sequence_model_scores,source_rank_labels
    from src.tools.factor_analysis_tool import FactorAnalysisTool
    assert p['statistical_model']==PARAMETERS and p['feature_names']==list(FEATURES)
    source=HERE.parent/'qlib_daily_lgbm_native_20261115_v1/runtime/daily_inputs'
    meta=read(source/'metadata.json');index=pd.DatetimeIndex(meta['dates']);codes=pd.Index(meta['symbols'])
    raw=np.load(source/'features.npy',mmap_mode='r');columns=[meta['feature_names'].index(n) for n in FEATURES]
    bank=np.array(raw[:,:,columns],order='C');bank.flags.writeable=False
    assert bank.shape==(1423,495,20) and bank.dtype==np.float32
    eligible=panel(source/'eligible.csv');labels=panel(source/'labels.csv')
    ends=pd.to_datetime(panel(source/'label_end.csv').iloc[:,0]);baseline=panel(source/'baseline_monthly_carried.csv')
    dates=index[(index>=pd.Timestamp('2023-03-31'))&(index<pd.Timestamp('2026-09-30'))]
    refits=pd.DatetimeIndex(read(HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/metadata.json')['evaluations'])
    assert len(dates)==877 and len(refits)==42 and refits.isin(dates).all()
    out=HERE/'runtime/models';out.mkdir(parents=True);store=HERE/'runtime/sdm';store.mkdir()
    save(HERE/'runtime/process.json',dict(pid=os.getpid(),started_at=datetime.now(timezone.utc).isoformat(),status='native_sequence_fitting',
         python=sys.executable,source_model='pytorch_gru_ts',evaluation_dates=877,refit_dates=42,threads=2))
    os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),
                      VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(HERE/'runtime'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    st=get_store();assert st.db_path.resolve()==(store/'strategy_store.db').resolve()
    registration=json.loads(SdmRegisterTool().execute(artifact_type='strategy',name=HERE.name,universe='equity_us',
        source_url=f"https://github.com/microsoft/qlib/blob/{p['source_commit']}/examples/benchmarks/GRU/workflow_config_gru_Alpha158.yaml",
        signal_definition=p['hypothesis'],intended_use='Native sequence predictive research before conditional same-contract cash accounts',
        limitations=';'.join(p['known_differences'])))
    save(HERE/'runtime/sdm_registration.json',registration);assert registration['status']=='ok';aid=registration['artifact']['id']
    save(HERE/'runtime/bench_before.json',[asdict(b) for b in st.get_bench_history(aid)])
    target=source_rank_labels(labels,eligible);target.to_csv(out/'normalized_labels.csv')
    records=[];receipts=[];daily=[]
    def resources():
        if shutil.disk_usage(HERE).free<p['resources']['minimum_free_bytes']:raise RuntimeError('Frozen free-disk floor reached;UNKNOWN,not a shortened result')
        size=sum(q.stat().st_size for q in HERE.rglob('*') if q.is_file())
        if size>p['resources']['maximum_study_bytes']:raise RuntimeError('Frozen study-size cap reached;UNKNOWN')
    def fit(train,valid,normalizer):
        resources();day=refits[len(records)];stamp=str(day.date());started=time.monotonic()
        row=dict(decision=stamp,status='fitting',training_rows=len(train),validation_rows=len(valid),started_at=datetime.now(timezone.utc).isoformat())
        atomic(out/'current_fit.json',row);print('START_NATIVE_SEQUENCE_FIT',stamp,len(train),len(valid),flush=True)
        epochs=[]
        def epoch(r):
            resources();epochs.append(r);atomic(out/(stamp+'.epochs.json'),epochs)
            atomic(out/'current_fit.json',{**row,**r,'elapsed_seconds':time.monotonic()-started,'heartbeat':datetime.now(timezone.utc).isoformat()})
            print('SEQUENCE_EPOCH',stamp,r['epoch'],'valid_mse',r['valid_mse'],'best',r['best_epoch'],'seconds',round(time.monotonic()-started,2),flush=True)
        model=SourceGRU().fit(train,valid,normalizer,epoch_callback=epoch);path=out/(stamp+'.pt');model.save(path)
        from src.quantlib.session_sequence_learning import SessionSequences
        probe=SessionSequences(valid.bank,valid.coordinates[-17:],20)
        restored=SourceGRU().load(path)
        np.testing.assert_array_equal(model.predict(probe),restored.predict(probe));del restored
        record=dict(decision=stamp,model_path=str(path),model_sha256=sha(path),elapsed_seconds=time.monotonic()-started,
                    checkpoint_reload_predictions_exact=17,**model.record)
        records.append(record);atomic(out/'fit_records.json',records)
        atomic(out/'current_fit.json',{**row,'status':'fit_completed','epochs':record['epochs_completed'],
                    'best_epoch':record['best_epoch'],'completed_at':datetime.now(timezone.utc).isoformat()})
        print('DONE_NATIVE_SEQUENCE_FIT',stamp,'epochs',record['epochs_completed'],'seconds',round(record['elapsed_seconds'],2),flush=True)
        return model
    def persist(day,scores,row,fits):
        scores.to_frame().T.to_csv(out/'scores_progress.csv',mode='a',header=not(out/'scores_progress.csv').exists())
        daily.append(row)
        atomic(out/'native_daily_records.json',daily);atomic(out/'native_fit_partitions.json',fits)
    try:
        result=sequence_model_scores(bank,index,codes,list(FEATURES),eligible,target,ends,fit,
             evaluation_dates=dates,refit_dates=refits,after_prediction=persist)
        assert len(records)==42 and len(result['fit_records'])==42 and len(result['daily_records'])==877
        scores=result['scores'];scores.to_csv(out/'scores.csv')
        pd.testing.assert_frame_equal(scores,panel(out/'scores_progress.csv'),check_names=False,check_exact=True)
        assert int(scores.notna().sum(axis=1).min())>=50
        summaries={}
        for split,subset in [('all',dates),('first_half',dates[:len(dates)//2]),('second_half',dates[len(dates)//2:])]:
            for name,frame in [('model',scores),('same_mask_carried_baseline',baseline.reindex(dates).where(scores.notna()))]:
                folder=out/'diagnostics'/split/name;folder.mkdir(parents=True)
                frame.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
                response=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
                receipts.append(dict(split=split,name=name,result=response));atomic(out/'factor_receipts.json',receipts);assert response['status']=='ok',response
                if name=='model':summaries[split]=read(folder/'analysis/ic_summary.json')
        passed=all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 for s in summaries.values())
        save(HERE/'results.json',dict(status='predictive_pass_dedup_and_accounts_pending' if passed else'predictive_rejection',summaries=summaries,
            primary_model_fits=42,daily_predictions=877,actual_factor_analysis_calls=6,predictive_gate=bool(passed),
            conditional_account_admission=False,dedup_pending=bool(passed),actual_accounts=0,actual_benches=0,
            account_CAGR=None,account_maximum_drawdown=None,goal_complete=False,independent_OOS=False))
        print('NATIVE_SEQUENCE_PREDICTIVE_RESULT',summaries,'passed',passed,flush=True)
    except Exception as error:
        save(out/'failure.json',dict(error=str(error),traceback=traceback.format_exc(),completed_model_fits=len(records),
            completed_daily_predictions=len(daily),actual_factor_analysis_calls=len(receipts),
            full_window_account_result='UNKNOWN',no_fallback_or_retuning=True,goal_complete=False));raise
    finally:
        disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=aid,
            reason='Sequence predictive research only;retain rejection/UNKNOWN;conditional native account chain required before return claim'))
        save(HERE/'runtime/sdm_disable.json',disabled);assert disabled['status']=='ok'
        save(HERE/'runtime/bench_readback.json',[asdict(b) for b in st.get_bench_history(aid)])
        process=read(HERE/'runtime/process.json');process.update(status='terminal_success' if(HERE/'results.json').exists() else'terminal_failure',
            completed_at=datetime.now(timezone.utc).isoformat(),completed_model_fits=len(records),completed_daily_predictions=len(daily))
        save(HERE/'runtime/process.json',process)
        for group in ['files','source_files','input_files','dependency_files']:
            for path,h in freeze[group].items():assert sha(path)==h,path
        for path,h in p['original14financial_files_exact'].items():assert sha(path)==h,path

if __name__=='__main__':main()
