"""Fit frozen reference trees through native learning clocks; score diagnostics only."""
import json
import sys
import traceback
import numpy as np
import pandas as pd
from common import HERE, read, save, sha, verify_freeze
from prepare_features import panel
from src.quantlib.factor_learning import monthly_model_scores
from src.tools.factor_analysis_tool import FactorAnalysisTool

def main():
    protocol=verify_freeze();source=HERE/'runtime/features'
    verification=read(source/'verification.json')
    for path,digest in verification['source_dependencies'].items():assert sha(path)==digest,path
    features={name:panel(source/(name+'.csv')) for name in protocol['factor_ids']}
    baseline=panel(source/'baseline.csv');labels=panel(source/'labels.csv')
    ends=pd.to_datetime(pd.read_csv(source/'label_ends.csv',index_col=0,parse_dates=True).iloc[:,0])
    dates=pd.DatetimeIndex(verification['evaluation_dates'])
    deps=[Path for Path in source.glob('*.csv')]+[source/'verification.json',HERE/'train_models.py',HERE/'prepare_features.py',HERE/'common.py']
    prediction_freeze=HERE/'prediction_freeze.json'
    assert not prediction_freeze.exists()
    save(prediction_freeze,dict(protocol_sha256=sha(HERE/'protocol.json'),before_first_real_model_prediction=True,inputs={str(p):sha(p) for p in deps},
        label_contract=verification['label_basis'],nonordinary_event_labels_censored=verification['censored_event_labels']))
    out=HERE/'runtime/models';out.mkdir(parents=True,exist_ok=False)
    sys.path.insert(0,str(HERE/'runtime/deps'))
    import lightgbm as lgb
    assert lgb.__version__=='4.6.0'
    model=protocol['model'];fit_records=[]
    def callback(archive=True):
        calls=[0]
        def fit(train_x,train_y,valid_x,valid_y,live_x):
            day=dates[calls[0]];calls[0]+=1
            train=lgb.Dataset(train_x,label=train_y,feature_name=list(features))
            valid=lgb.Dataset(valid_x,label=valid_y,reference=train)
            booster=lgb.train(model['parameters'],train,num_boost_round=model['num_boost_round'],valid_sets=[train,valid],valid_names=['train','valid'],callbacks=[lgb.early_stopping(model['early_stopping_rounds'],verbose=False)])
            prediction=booster.predict(live_x,num_iteration=booster.best_iteration)
            if archive:
                name=str(day.date());booster.save_model(str(out/(name+'.txt')))
                fit_records.append(dict(decision=name,best_iteration=booster.best_iteration,best_score=booster.best_score,prediction_range=float(np.ptp(prediction)),feature_importance=dict(zip(features,booster.feature_importance(importance_type='gain').tolist()))))
                save(out/'fit_records.json',fit_records)
                print('MODEL',name,'iteration',booster.best_iteration,'range',float(np.ptp(prediction)),flush=True)
            return prediction
        return fit
    kwargs=dict(evaluation_dates=dates,window=model['training_window_calendar_months'],validation_months=model['validation_admissible_month_blocks'],minimum_train_months=model['minimum_training_month_blocks'])
    try:
        result=monthly_model_scores(features,baseline,labels,ends,callback(),**kwargs)
    except Exception as exc:
        save(out/'failure.json',dict(error=str(exc),traceback=traceback.format_exc(),outcome='REJECT_FIRST_FROZEN_MODEL',no_tuning_or_fallback=True,completed_statistical_fits=len(fit_records),native_accounts=0,goal_complete=False))
        raise
    assert len(fit_records)==len(dates) and all(r['fitted'] for r in result['records'])
    tree=result['scores'];tree.to_csv(out/'tree.csv')
    blend=(baseline.reindex(dates).rank(axis=1,pct=True)+tree.rank(axis=1,pct=True))/2
    blend.to_csv(out/'score_blend.csv');baseline.reindex(dates).to_csv(out/'baseline.csv')
    save(out/'training_records.json',result['records'])
    # Refit the whole prefix twice: unfinished labels are perturbed by END
    # clock, including labels whose observation lies before the decision.
    pivot=dates[len(dates)//2];prefix_dates=dates[dates<=pivot]
    altered=labels.copy();altered.loc[ends>pivot]*=-13
    changed={name:frame.copy() for name,frame in features.items()}
    for frame in changed.values():frame.loc[frame.index>pivot]*=-17
    audited=monthly_model_scores(changed,baseline,altered,ends,callback(False),**{**kwargs,'evaluation_dates':prefix_dates})
    pd.testing.assert_frame_equal(tree.loc[:pivot],audited['scores'],check_exact=True)
    truncated=monthly_model_scores({name:frame.loc[:pivot] for name,frame in features.items()},baseline.loc[:pivot],labels.loc[:pivot],ends.loc[:pivot],callback(False),**{**kwargs,'evaluation_dates':prefix_dates})
    pd.testing.assert_frame_equal(tree.loc[:pivot],truncated['scores'],check_exact=True)
    receipts=[]
    for split,subset in [('all',dates),('first_half',dates[:len(dates)//2]),('second_half',dates[len(dates)//2:])]:
        folder=out/'diagnostics'/split;folder.mkdir(parents=True)
        y=labels.reindex(subset);y.to_csv(folder/'returns.csv')
        for name,frame in {**features,'baseline':baseline,'tree':tree,'score_blend':blend}.items():
            frame.reindex(subset).where(y.notna()).to_csv(folder/(name+'.csv'))
            receipt=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv'),output_dir=str(folder/name),n_groups=5))
            receipts.append(dict(split=split,factor=name,result=receipt,factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv')))
            save(out/'factor_receipts.json',receipts)
            # Honest insufficient coverage is retained as a failed diagnostic.
    save(out/'verification.json',dict(fits=len(fit_records),months=len(dates),all_evaluation_months_fitted=True,future_unfinished_labels_and_features_perturbed_invariant=True,truncated_history_invariant=True,
        predictions_independent_of_live_future_label_availability='validated by native tests',factor_analysis_calls=len(receipts),successful_factor_analysis_calls=sum(r['result']['status']=='ok' for r in receipts),native_accounts=0,goal_complete=False,production_eligible=False))
    print('MODELS_COMPLETE',len(dates),'DIAGNOSTICS',len(receipts),flush=True)

if __name__=='__main__':main()
