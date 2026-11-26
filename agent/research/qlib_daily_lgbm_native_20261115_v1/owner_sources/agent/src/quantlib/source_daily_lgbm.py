"""Pinned Qlib LGBModel statistics for native daily maturity clocks."""
from importlib import import_module
import numpy as np
from src.quantlib.annual_forest import array_digest

PARAMETERS=dict(objective='mse',colsample_bytree=.8879,learning_rate=.2,subsample=.8789,
                lambda_l1=205.6999,lambda_l2=580.9768,max_depth=8,num_leaves=210,
                num_threads=2,verbosity=-1,seed=0,deterministic=True,force_col_wise=True)

class SourceDailyLGBM:
    """Statistical model only; no accounts, labels or warmup fallback."""
    def __init__(self,feature_names):
        if not feature_names or len(set(feature_names))!=len(feature_names):raise ValueError('Ordered unique feature names required')
        self.names=list(feature_names);self.params=dict(PARAMETERS);self.model=None;self.record=None

    def fit(self,train_x,train_y,valid_x,valid_y):
        lgb=import_module('lightgbm')
        if lgb.__version__!='4.6.0':raise ValueError('Pinned LightGBM4.6.0 required')
        x,y,v,z=[np.asarray(a)for a in [train_x,train_y,valid_x,valid_y]]
        if (x.ndim!=2 or v.ndim!=2 or y.shape!=(len(x),)or z.shape!=(len(v),)
            or x.shape[1]!=len(self.names)or v.shape[1]!=len(self.names)or not len(x)or not len(v)
            or not np.isfinite(y).all()or not np.isfinite(z).all()or np.isinf(x).any()or np.isinf(v).any()
            or not np.isfinite(x).any(axis=1).all()or not np.isfinite(v).any(axis=1).all()):
            raise ValueError('Aligned finite targets and native-missing feature rows required')
        train=lgb.Dataset(x,label=y,free_raw_data=False);valid=lgb.Dataset(v,label=z,free_raw_data=False)
        metrics={}
        self.model=lgb.train(self.params,train,num_boost_round=1000,valid_sets=[train,valid],valid_names=['train','valid'],
                             callbacks=[lgb.log_evaluation(0),lgb.record_evaluation(metrics),lgb.early_stopping(50,verbose=False)])
        self.record=dict(best_iteration=int(self.model.best_iteration),saved_trees=self.model.num_trees(),
                         maximum_rounds=1000,early_stopping_rounds=50,training_rows=len(y),validation_rows=len(z),
                         **{key+'_sha256':array_digest(a)for key,a in zip(['train_x','train_y','valid_x','valid_y'],[x,y,v,z])})
        self.metrics=metrics
        return self

    def predict(self,features):
        if self.model is None:raise ValueError('Model must be fitted')
        x=np.asarray(features)
        if x.ndim!=2 or x.shape[1]!=len(self.names)or np.isinf(x).any()or not np.isfinite(x).any(axis=1).all():raise ValueError('Explicit known live feature rows required')
        return np.asarray(self.model.predict(x,num_threads=2),dtype=float)
