"""Statistical callback only; native factor_learning owns label maturity."""
from importlib import import_module
import numpy as np
import pandas as pd
from src.quantlib.annual_forest import array_digest

PARAMETERS=dict(objective='mse',colsample_bytree=.8879,learning_rate=.2,subsample=.8789,
                lambda_l1=205.6999,lambda_l2=580.9768,max_depth=8,num_leaves=210,
                num_threads=2,verbosity=-1,seed=0,deterministic=True,force_col_wise=True)

class SourceDoubleEnsemble:
    def __init__(self,feature_names):
        if not feature_names or len(set(feature_names))!=len(feature_names):
            raise ValueError('Ordered unique model feature names required')
        self.names=list(feature_names);self.model=None;self.last_record=None

    def __call__(self,train_x,train_y,valid_x,valid_y,live_x):
        backend=import_module('lightgbm')
        if backend.__version__!='4.6.0':raise ValueError('Pinned cached LightGBM4.6.0 required')
        from src.quantlib.vendor_qlib_double_ensemble import DEnsembleStatistics
        arrays=[np.asarray(x,dtype=float)for x in [train_x,train_y,valid_x,valid_y,live_x]]
        x,y,v,z,live=arrays
        if (x.ndim!=2 or v.ndim!=2 or live.ndim!=2 or y.shape!=(len(x),)or z.shape!=(len(v),)
            or any(a.shape[1]!=len(self.names)for a in [x,v,live])or not len(x)or not len(v)or not len(live)
            or not np.isfinite(y).all()or not np.isfinite(z).all()
            or any(np.isinf(a).any()for a in [x,v,live])or not np.isfinite(x).any(axis=1).all()
            or not np.isfinite(v).any(axis=1).all()or not np.isfinite(live).any(axis=1).all()):
            raise ValueError('Aligned finite-target/native-missing feature arrays required')
        def frame(a,b):
            return pd.concat({'feature':pd.DataFrame(a,columns=self.names),
                              'label':pd.DataFrame({'LABEL0':b})},axis=1)
        history=[];weight_arrays=[]
        class ObservedStatistics(DEnsembleStatistics):
            def train_submodel(inner,df_train,df_valid,weights,features):
                weight=np.asarray(weights,dtype=float)
                if not np.isfinite(weight).all()or not(weight>0).all():raise ValueError('Source weights must be finite and positive')
                history.append(dict(features=list(features),weights_sha256=array_digest(weight),weights_min=float(weight.min()),weights_max=float(weight.max()),weights_mean=float(weight.mean())))
                weight_arrays.append(weight.copy())
                return super().train_submodel(df_train,df_valid,weights,features)
        model=ObservedStatistics(base_model='gbm',loss='mse',num_models=3,enable_sr=True,enable_fs=True,
                                 alpha1=1,alpha2=1,bins_sr=10,bins_fs=5,decay=.5,
                                 sample_ratios=[.8,.7,.6,.5,.4],sub_weights=[1,1,1],epochs=28,
                                 early_stopping_rounds=None,**PARAMETERS)
        model.fit_frames(frame(x,y),frame(v,z))
        prediction=model.predict_frame(pd.DataFrame(live,columns=self.names)).to_numpy(dtype=float)
        if prediction.shape!=(len(live),)or not np.isfinite(prediction).all():raise ValueError('One finite ensemble prediction per live row required')
        self.model=model;self.weight_arrays=weight_arrays
        self.last_record={k+'_sha256':array_digest(a)for k,a in zip(['train_x','train_y','valid_x','valid_y','live_x'],arrays)}
        self.last_record.update(submodels=history,tree_counts=[m.num_trees()for m in model.ensemble],
                                total_trees=sum(m.num_trees()for m in model.ensemble),prediction_range=float(np.ptp(prediction)))
        return prediction
