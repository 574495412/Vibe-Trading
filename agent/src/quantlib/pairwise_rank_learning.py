"""Native mature monthly query groups and fixed pre-evaluation ranker fitting.

No account simulator or NAV. Local adaptation of arXiv2012.07149v1's
rank:pairwise/ndcg search and frozen-model inference, not a CRSP replication.
"""
from importlib import import_module
import json

import numpy as np
import pandas as pd

from src.quantlib.annual_forest import array_digest
from src.quantlib.factor_learning import matured_monthly_split

GRID=dict(eta=[1e-6,1e-5,1e-4,1e-3,1e-2,.1,1.],rounds=[5,10,20,40,80,160,320],depth=[2,4,6,8,10])
BASE_PARAMETERS=dict(objective='rank:pairwise',eval_metric='ndcg',tree_method='hist',device='cpu',
                     base_score=.5,seed=0,nthread=2,verbosity=0)


def decile_grades(values):
    """Source1..10 relevance; equal finite returns retain equal average rank.

    Tie handling is an explicit local choice; no ticker-dependent target bins.
    """
    x=np.asarray(values,dtype=float)
    if x.ndim!=1 or len(x)<10 or not np.isfinite(x).all():
        raise ValueError('At least10 finite same-query outcomes required')
    return np.ceil(pd.Series(x).rank(method='average',pct=True).to_numpy()*10).astype(np.int32)


def validate_queries(x,y,groups):
    x=np.asarray(x,dtype=float);y=np.asarray(y);groups=np.asarray(groups)
    if (x.ndim!=2 or y.shape!=(len(x),)or groups.ndim!=1 or not len(groups)
        or groups.dtype.kind not in 'iu' or (groups<10).any()or int(groups.sum())!=len(x)
        or not np.isfinite(y).all()or not np.equal(y,np.floor(y)).all()or not((y>=1)&(y<=10)).all()
        or np.isinf(x).any()or not np.isfinite(x).any(axis=1).all()):
        raise ValueError('Aligned grouped rows with1..10integer grades and finite-or-missing features required')
    return x,y.astype(np.int32),groups.astype(np.uint32)


def rank_training_queries(features,baseline,labels,label_ends,asof,*,stock_feature_count,
                           window=24,validation_months=6,minimum_train_months=12):
    """Keep complete months in one partition; price observation eligibility
    cannot be rescued by repeating a known common macro field across stocks.
    """
    if not isinstance(features,dict)or type(stock_feature_count)is not int or not 1<=stock_feature_count<=len(features):
        raise ValueError('Ordered features with explicit stock-information count required')
    if not isinstance(baseline,pd.DataFrame)or not baseline.index.equals(labels.index)or not baseline.columns.equals(labels.columns):
        raise ValueError('Exact baseline/label axes required')
    names=list(features);arrays=[]
    for name,frame in features.items():
        if not frame.index.equals(baseline.index)or not frame.columns.equals(baseline.columns):
            raise ValueError('Exact feature axes required')
        a=frame.astype(float).to_numpy();a=np.where(np.isfinite(a),a,np.nan);arrays.append(a)
    tensor=np.stack(arrays,axis=-1)
    split=matured_monthly_split(baseline.index,label_ends,asof,window=window,
        validation_months=validation_months,minimum_train_months=minimum_train_months)
    if split is None:raise ValueError('Insufficient mature initial history;no evaluation-window warmup fallback')
    def pack(dates):
        xx=[];yy=[];groups=[];rows=[]
        for day in dates:
            pos=baseline.index.get_loc(day);x=tensor[pos];raw=labels.loc[day].to_numpy(dtype=float)
            mask=(baseline.loc[day].notna().to_numpy()&np.isfinite(x[:,:stock_feature_count]).any(axis=1)&np.isfinite(raw))
            if int(mask.sum())<100:raise ValueError('At least100mature source rows per month required')
            grades=decile_grades(raw[mask]);xx.append(x[mask]);yy.append(grades);groups.append(int(mask.sum()))
            rows.extend(dict(month=str(day.date()),symbol=s,mature_at=str(label_ends.loc[day].date()),raw_return=float(v),grade=int(g))
                for s,v,g in zip(baseline.columns[mask],raw[mask],grades))
        x=np.concatenate(xx);y=np.concatenate(yy);g=np.asarray(groups,dtype=np.uint32)
        validate_queries(x,y,g);return dict(x=x,y=y,groups=g,rows=rows,months=[str(d.date())for d in dates])
    train,valid=pack(split.train),pack(split.valid)
    record=dict(asof=str(pd.Timestamp(asof).date()),feature_names=names,stock_feature_count=stock_feature_count,
        train_months=train['months'],valid_months=valid['months'],purged_months=[str(d.date())for d in split.purged])
    for role,packed in [('train',train),('valid',valid)]:
        record.update({role+'_'+k+'_sha256':array_digest(packed[k])for k in ['x','y','groups']})
    return dict(train=train,valid=valid,record=record)


class FrozenPairwiseRanker:
    """One50-iteration pre-evaluation Hyperopt search; frozen fitted weights.

    The source uses GPU hist;CPU hist/XGBoost2.1.4 and deterministic seed0 are
    explicit compatibility choices. Trial duplicates remain actual fits and
    are reported, not called independent strategies. No early-stopping rescue.
    """
    def __init__(self,names):
        if not names or len(names)!=len(set(names)):raise ValueError('Unique ordered feature names required')
        self.names=list(names);self.model=None;self.records=[];self.selected_trial=None

    def fit(self,packed,*,on_trial):
        xgb=import_module('xgboost');hyperopt=import_module('hyperopt')
        if xgb.__version__!='2.1.4' or hyperopt.__version__!='0.2.7':raise ValueError('Pinned XGBoost2.1.4/Hyperopt0.2.7required')
        if not callable(on_trial):raise ValueError('Inspectable trial persistence callback required')
        sets=[]
        for role in ['train','valid']:
            q=packed[role];x,y,g=validate_queries(q['x'],q['y'],q['groups'])
            if x.shape[1]!=len(self.names):raise ValueError('Feature count mismatch')
            d=xgb.DMatrix(x,label=y,feature_names=self.names);d.set_group(g);sets.append(d)
        train,valid=sets;best=[float('inf')]
        space={k:hyperopt.hp.choice(k,v)for k,v in GRID.items()}
        trials=hyperopt.Trials()
        def objective(choice):
            params=dict(BASE_PARAMETERS,eta=float(choice['eta']),max_depth=int(choice['depth']))
            rounds=int(choice['rounds']);history={}
            model=xgb.train(params,train,num_boost_round=rounds,evals=[(valid,'valid')],evals_result=history,verbose_eval=False)
            score=float(history['valid']['ndcg'][-1])
            if not np.isfinite(score)or not 0<=score<=1:raise ValueError('Finite grouped validationNDCGrequired')
            raw=bytes(model.save_raw(raw_format='json'));pred=model.predict(valid,iteration_range=(0,0))
            if not np.isfinite(pred).all():raise ValueError('Finite validation scores required')
            index=len(self.records)
            row=dict(trial=index,eta=params['eta'],max_depth=params['max_depth'],rounds=rounds,
                actual_boosted_rounds=int(model.num_boosted_rounds()),validation_ndcg=score,
                validation_prediction_sha256=array_digest(pred),validation_unique_scores=int(np.unique(pred).size),
                parameters=params,valid_curve=history['valid']['ndcg'])
            on_trial(index,raw,row,pred)
            self.records.append(row)
            if -score<best[0]:best[0]=-score;self.model=model;self.selected_trial=index
            return dict(loss=-score,status=hyperopt.STATUS_OK,trial=index)
        hyperopt.fmin(objective,space,algo=hyperopt.tpe.suggest,max_evals=50,trials=trials,
            rstate=np.random.default_rng(0),show_progressbar=False,verbose=False)
        if len(self.records)!=50 or self.model is None:raise ValueError('Complete50actualfit evaluations required')
        self.search_record=dict(actual_fits=50,selected_trial=self.selected_trial,
            distinct_parameter_sets=len({(r['eta'],r['max_depth'],r['rounds'])for r in self.records}),
            selected_validation_ndcg=-best[0],source_grid=GRID,base_parameters=BASE_PARAMETERS,
            optimizer='Hyperopt0.2.7TPE,default settings,50trials,Generatorseed0',
            training_record=packed['record'])
        return self

    def predict(self,x):
        if self.model is None:raise ValueError('A frozen fitted model is required')
        x=np.asarray(x,dtype=float)
        if x.ndim!=2 or x.shape[1]!=len(self.names)or np.isinf(x).any()or not np.isfinite(x).any(axis=1).all():
            raise ValueError('Observed finite-or-missing feature rows required')
        xgb=import_module('xgboost')
        return np.asarray(self.model.predict(xgb.DMatrix(x,feature_names=self.names),iteration_range=(0,0)),dtype=float)


def frozen_rank_scores(model,features,baseline,dates,*,stock_feature_count):
    """Inference has no labels argument and never refits on future samples."""
    if (not isinstance(dates,pd.DatetimeIndex)or not dates.is_unique or not dates.is_monotonic_increasing
            or not dates.isin(baseline.index).all()or list(features)!=model.names):
        raise ValueError('Ordered observed inference dates and model feature identity required')
    scores=pd.DataFrame(np.nan,index=dates,columns=baseline.columns);rows=[]
    for day in dates:
        x=np.column_stack([frame.loc[day].to_numpy(dtype=float)for frame in features.values()]);x=np.where(np.isfinite(x),x,np.nan)
        known=baseline.loc[day].notna().to_numpy()&np.isfinite(x[:,:stock_feature_count]).any(axis=1)
        y=model.predict(x[known])
        if y.shape!=(int(known.sum()),)or not np.isfinite(y).all()or np.ptp(y)<=1e-12:
            raise ValueError('Finite nondegenerate frozen-model scores required at every decision')
        scores.loc[day,baseline.columns[known]]=y
        rows.append(dict(decision=str(day.date()),rows=int(known.sum()),unique_scores=int(np.unique(y).size),
            live_x_sha256=array_digest(x[known]),prediction_sha256=array_digest(y)))
    return dict(scores=scores,records=rows)
