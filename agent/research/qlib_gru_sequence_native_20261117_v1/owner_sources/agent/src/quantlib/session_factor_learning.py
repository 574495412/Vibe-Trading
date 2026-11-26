"""Native daily-observation learning clocks; no trading or account returns."""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from backtest.loaders.cboe_vix import _calendar
from src.quantlib.annual_forest import array_digest

@dataclass(frozen=True)
class MaturedSessionSplit:
    train:pd.DatetimeIndex
    valid:pd.DatetimeIndex
    purged:pd.DatetimeIndex
    decision:pd.Timestamp

def matured_session_split(index,label_ends,asof,*,window=24,validation_months=6,minimum_train_months=12):
    """Whole prior calendar-month blocks, known targets and boundary purge.

    Current-month observations are excluded. All cross-sectional rows for one
    session share a partition. A future label is never treated as matured just
    because its feature date is before the current refit decision.
    """
    _calendar(index)
    if (not isinstance(label_ends,pd.Series)or not label_ends.index.equals(index)
        or not pd.api.types.is_datetime64_any_dtype(label_ends.dtype)or label_ends.dt.tz is not None
        or label_ends.isna().any()or not(label_ends.to_numpy()>index.to_numpy()).all()):
        raise ValueError('Aligned later local target endpoints required')
    if (any(type(n)is not int or n<1 for n in [window,validation_months,minimum_train_months])
        or window<validation_months+minimum_train_months):raise ValueError('Valid positive train/validation month windows required')
    asof=pd.Timestamp(asof)
    if asof.tz is not None or asof not in index:raise ValueError('Observed local refit decision required')
    upper=asof.to_period('M').start_time;lower=(asof.to_period('M')-window).start_time
    valid_lower=(asof.to_period('M')-validation_months).start_time
    history=index[(index>=lower)&(index<upper)&label_ends.le(asof).to_numpy()]
    valid=history[history>=valid_lower];candidate=history[history<valid_lower]
    if not len(valid):return None
    allowed=label_ends.reindex(candidate).le(valid[0]).to_numpy()
    train=candidate[allowed];purged=candidate[~allowed]
    if len(train.to_period('M').unique())<minimum_train_months or len(valid.to_period('M').unique())<validation_months:return None
    return MaturedSessionSplit(train=train,valid=valid,purged=purged,decision=asof)

def session_model_scores(features,index,codes,feature_names,eligible,labels,label_ends,fit_model,*,evaluation_dates,refit_dates,window=24,validation_months=6,minimum_train_months=12,minimum_rows=100):
    """Fit on daily rows at explicit refits; predict each observed daily close.

    `fit_model(train_x,train_y,valid_x,valid_y)` returns a statistical predictor
    with `predict(live_x)`. No warmup or fit failure becomes a baseline score.
    Input features may be a read-only memmap; neither quotes nor raw UNKNOWN
    cells are imputed. Labels must already have the declared source transform.
    """
    _calendar(index);codes=pd.Index(codes)
    if (not isinstance(features,np.ndarray)or features.shape!=(len(index),len(codes),len(feature_names))
        or not np.issubdtype(features.dtype,np.floating)or not codes.is_unique
        or len(set(feature_names))!=len(feature_names)or len(feature_names)<2):
        raise ValueError('Aligned daily feature tensor and unique named axes required')
    for frame in [eligible,labels]:
        if not isinstance(frame,pd.DataFrame)or not frame.index.equals(index)or not frame.columns.equals(codes):raise ValueError('Exact daily label/eligibility axes required')
    if eligible.isna().any().any()or not all(pd.api.types.is_bool_dtype(x)for x in eligible.dtypes):raise ValueError('Known Boolean daily eligibility required')
    if (not isinstance(evaluation_dates,pd.DatetimeIndex)or evaluation_dates.empty or evaluation_dates.tz is not None
        or not evaluation_dates.is_unique or not evaluation_dates.is_monotonic_increasing or not evaluation_dates.isin(index).all()
        or not isinstance(refit_dates,pd.DatetimeIndex)or refit_dates.empty or not refit_dates.is_unique
        or not refit_dates.is_monotonic_increasing or not refit_dates.isin(evaluation_dates).all()
        or refit_dates[0]!=evaluation_dates[0]or type(minimum_rows)is not int or minimum_rows<1 or not callable(fit_model)):
        raise ValueError('Explicit observed evaluation/refit schedule and callback required')
    scores=pd.DataFrame(np.nan,index=evaluation_dates,columns=codes);fits=[];daily=[];model=None;model_day=None
    def pack(dates):
        positions=index.get_indexer(dates);xx=features[positions].reshape(-1,len(feature_names))
        yy=labels.reindex(dates).to_numpy(dtype=float).ravel();allowed=eligible.reindex(dates).to_numpy().ravel()
        valid=allowed&np.isfinite(yy)&np.isfinite(xx).any(axis=1)
        return xx[valid],yy[valid]
    for day in evaluation_dates:
        if day in refit_dates:
            split=matured_session_split(index,label_ends,day,window=window,validation_months=validation_months,minimum_train_months=minimum_train_months)
            if split is None:raise ValueError('Insufficient matured daily train/validation history;no fallback')
            x,y=pack(split.train);v,z=pack(split.valid)
            if min(len(y),len(z))<minimum_rows:raise ValueError('Insufficient known daily training/validation rows')
            model=fit_model(x,y,v,z)
            if not callable(getattr(model,'predict',None)):raise ValueError('Statistical predictor required')
            model_day=day
            fits.append(dict(decision=str(day.date()),train_first=str(split.train[0].date()),train_last=str(split.train[-1].date()),valid_first=str(split.valid[0].date()),valid_last=str(split.valid[-1].date()),training_sessions=len(split.train),validation_sessions=len(split.valid),training_rows=len(y),validation_rows=len(z),purged_sessions=[str(d.date())for d in split.purged],latest_training_label_end=str(label_ends.reindex(split.train).max().date()),latest_validation_label_end=str(label_ends.reindex(split.valid).max().date()),**{key+'_sha256':array_digest(a)for key,a in zip(['train_x','train_y','valid_x','valid_y'],[x,y,v,z])}))
        live=features[index.get_loc(day)];known=eligible.loc[day].to_numpy()&np.isfinite(live).any(axis=1)
        if known.sum()<2:raise ValueError('Insufficient live daily feature observations')
        predicted=np.asarray(model.predict(live[known]),dtype=float)
        if predicted.shape!=(int(known.sum()),)or not np.isfinite(predicted).all():raise ValueError('One finite daily forecast per live asset required')
        if np.ptp(predicted)<=1e-12:raise ValueError('Degenerate daily forecast;no alphabetical selection fallback')
        scores.loc[day,codes[known]]=predicted
        daily.append(dict(decision=str(day.date()),model_decision=str(model_day.date()),live_assets=int(known.sum()),live_x_sha256=array_digest(live[known])))
    return dict(scores=scores,fit_records=fits,daily_records=daily,feature_names=list(feature_names))
