"""Native monthly learning clocks; no portfolio returns or execution here."""
from dataclasses import dataclass
import numpy as np
import pandas as pd


@dataclass(frozen=True)
class MaturedMonthSplit:
    train: pd.DatetimeIndex
    valid: pd.DatetimeIndex
    decision: pd.Timestamp
    purged: pd.DatetimeIndex


def matured_monthly_split(decisions, label_ends, asof, *, window=24, validation_months=6, minimum_train_months=12):
    """Select complete month blocks with known labels and purge boundary overlaps.

    Entire cross-sections stay in one partition. Endpoints equal to a completed
    decision close are available; labels ending later are not. Training labels
    must also end no later than the first validation observation. A calendar
    gap stays a gap; this function never manufactures missing observations.
    Insufficient mature history returns None for a caller-declared warmup rule.
    """
    if (not isinstance(decisions,pd.DatetimeIndex) or not len(decisions)
            or decisions.tz is not None or not decisions.is_unique
            or not decisions.is_monotonic_increasing or not decisions.to_period('M').is_unique):
        raise ValueError('Unique ordered local monthly decision labels required')
    if (not isinstance(label_ends,pd.Series) or not label_ends.index.equals(decisions)
            or not pd.api.types.is_datetime64_any_dtype(label_ends.dtype)
            or label_ends.dt.tz is not None or label_ends.isna().any()
            or not (label_ends.to_numpy()>decisions.to_numpy()).all()):
        raise ValueError('Exactly aligned later local label endpoints required')
    if (any(isinstance(n,bool) or not isinstance(n,int) or n<1 for n in (window,validation_months,minimum_train_months))
            or window<validation_months+minimum_train_months):
        raise ValueError('Window must include positive train and validation month counts')
    asof=pd.Timestamp(asof)
    if asof.tz is not None or asof not in decisions:
        raise ValueError('Observed local decision asof required')
    lower=(asof.to_period('M')-window).start_time
    history=decisions[(decisions>=lower)&(decisions<asof)&label_ends.le(asof).to_numpy()]
    if len(history)<minimum_train_months+validation_months:return None
    valid=history[-validation_months:];candidate=history[:-validation_months]
    allowed=label_ends.reindex(candidate).le(valid[0]).to_numpy()
    train=candidate[allowed];purged=candidate[~allowed]
    if len(train)<minimum_train_months:return None
    return MaturedMonthSplit(train=train,valid=valid,decision=asof,purged=purged)


def monthly_model_scores(features,baseline,labels,label_ends,fit_predict,*,evaluation_dates=None,
                         window=24,validation_months=6,minimum_train_months=12,minimum_rows=100,
                         unranked_features=(),rank_labels=True):
    """Build causal whole-month datasets and emit predictions for SignalEngine.

    The callback owns statistical model fitting only: `(train_x,train_y,
    valid_x,valid_y,live_x) -> one-dimensional predictions`. It must not compute
    funded returns. Native missing features remain NaN. Cross-sectional ranks
    use Qlib's `(rank-.5)*3.46` scale; no global learned normalization.
    Inference eligibility depends on baseline/features, never future labels.
    Warmup uses the declared baseline; invalid fitted datasets/predictions reject.
    Explicit unranked fields preserve caller-declared common macro levels or
    already transformed interactions. Otherwise a same-date common macro is
    collapsed by cross-sectional ranking. Raw labels are opt-in;defaults retain
    the original Qlib rank contract. Neither option infers publication clocks.
    """
    dates=baseline.index;columns=baseline.columns
    if not isinstance(baseline,pd.DataFrame) or not columns.is_unique or baseline.empty:
        raise ValueError('Nonempty unique baseline panel required')
    if not isinstance(features,dict) or len(features)<2 or not callable(fit_predict):
        raise ValueError('At least two aligned features and model callback required')
    if not labels.index.equals(dates) or not labels.columns.equals(columns):
        raise ValueError('Exact label axes required')
    if (not isinstance(unranked_features,(tuple,list)) or len(set(unranked_features))!=len(unranked_features)
            or not set(unranked_features)<=set(features) or type(rank_labels) is not bool):
        raise ValueError('Explicit unique unranked feature names and label transform required')
    ranked={}
    for name,frame in features.items():
        if not frame.index.equals(dates) or not frame.columns.equals(columns):
            raise ValueError('Exact feature axes required')
        admitted=frame.where(np.isfinite(frame)&baseline.notna())
        ranked[name]=admitted if name in unranked_features else (admitted.rank(axis=1,pct=True)-.5)*3.46
    target=labels.where(np.isfinite(labels)&baseline.notna())
    if rank_labels:target=(target.rank(axis=1,pct=True)-.5)*3.46
    evaluations=dates if evaluation_dates is None else evaluation_dates
    if (not isinstance(evaluations,pd.DatetimeIndex) or not len(evaluations) or not evaluations.is_unique
            or not evaluations.is_monotonic_increasing or not evaluations.isin(dates).all()
            or isinstance(minimum_rows,bool) or not isinstance(minimum_rows,int) or minimum_rows<1):
        raise ValueError('Valid evaluation dates and minimum sample count required')
    scores=pd.DataFrame(np.nan,index=evaluations,columns=columns);records=[]
    def pack(months):
        xx=np.column_stack([frame.reindex(months).to_numpy().ravel() for frame in ranked.values()])
        yy=target.reindex(months).to_numpy().ravel()
        mask=np.isfinite(yy)&np.isfinite(xx).any(axis=1)
        return xx[mask],yy[mask]
    for day in evaluations:
        split=matured_monthly_split(dates,label_ends,day,window=window,validation_months=validation_months,minimum_train_months=minimum_train_months)
        if split is None:
            scores.loc[day]=baseline.loc[day]
            records.append(dict(decision=str(day.date()),mode='warmup_baseline',fitted=False))
            continue
        train_x,train_y=pack(split.train);valid_x,valid_y=pack(split.valid)
        if min(len(train_y),len(valid_y))<minimum_rows:
            raise ValueError('Insufficient complete training or validation rows')
        live=np.column_stack([frame.loc[day].to_numpy() for frame in ranked.values()])
        eligible=baseline.loc[day].notna().to_numpy()&np.isfinite(live).any(axis=1)
        if eligible.sum()<2:raise ValueError('Insufficient live feature observations')
        predicted=np.asarray(fit_predict(train_x,train_y,valid_x,valid_y,live[eligible]),dtype=float)
        if predicted.shape!=(int(eligible.sum()),) or not np.isfinite(predicted).all():
            raise ValueError('One finite prediction per live asset required')
        if np.ptp(predicted)<=1e-12:raise ValueError('Degenerate model predictions cannot become alphabetical stock selection')
        scores.loc[day,columns[eligible]]=predicted
        records.append(dict(decision=str(day.date()),mode='model',fitted=True,
            train_months=[str(d.date()) for d in split.train],validation_months=[str(d.date()) for d in split.valid],
            purged_months=[str(d.date()) for d in split.purged],
            latest_training_label_end=str(label_ends.loc[split.train].max().date()),
            latest_validation_label_end=str(label_ends.loc[split.valid].max().date()),
            training_rows=len(train_y),validation_rows=len(valid_y),live_assets=int(eligible.sum()),
            training_known_feature_fractions=dict(zip(ranked,np.isfinite(train_x).mean(axis=0).tolist())),
            live_known_feature_fractions=dict(zip(ranked,np.isfinite(live[eligible]).mean(axis=0).tolist()))))
    return dict(scores=scores,records=records,feature_names=list(ranked))
