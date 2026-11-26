"""Native chronological sequence-learning interface; no account simulation.

Keeps full observed session history and per-stock identity. UNKNOWN raw fields
remain UNKNOWN here; only a model's training-fitted input processor may fill.
"""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from backtest.loaders.cboe_vix import _calendar
from src.quantlib.session_factor_learning import matured_session_split
from src.quantlib.annual_forest import array_digest


@dataclass(frozen=True)
class SessionSequences:
    bank: np.ndarray
    coordinates: np.ndarray
    steps: int
    targets: np.ndarray | None = None

    def __post_init__(self):
        b, c = self.bank, self.coordinates
        if (not isinstance(b, np.ndarray) or b.ndim != 3
            or not np.issubdtype(b.dtype, np.floating) or np.isinf(b).any()
            or type(self.steps) is not int or self.steps < 1
            or not isinstance(c, np.ndarray) or c.ndim != 2 or c.shape[1] != 2
            or not np.issubdtype(c.dtype, np.integer) or not len(c)
            or (c[:,0] < self.steps-1).any() or (c[:,0] >= len(b)).any()
            or (c[:,1] < 0).any() or (c[:,1] >= b.shape[1]).any()):
            raise ValueError('Observed full-length per-stock sequence coordinates required')
        if self.targets is not None and (self.targets.shape != (len(c),) or not np.isfinite(self.targets).all()):
            raise ValueError('One finite matured target per sequence required')

    def __len__(self):return len(self.coordinates)

    def batch(self, indices):
        """Batch-only materialization [sample, oldest-to-newest session, field]."""
        rows = self.coordinates[np.asarray(indices)]
        times = rows[:,0,None] + np.arange(1-self.steps, 1)
        return self.bank[times, rows[:,1,None], :]


def source_rank_labels(labels, eligible):
    if (not labels.index.equals(eligible.index) or not labels.columns.equals(eligible.columns)
        or eligible.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in eligible.dtypes)):
        raise ValueError('Aligned known Boolean eligibility required')
    return (labels.where(eligible & np.isfinite(labels)).rank(axis=1, pct=True)-.5)*3.46


def sequence_model_scores(features, index, codes, feature_names, eligible, labels,
                          label_ends, fit_model, *, evaluation_dates, refit_dates,
                          steps=20, window=24, validation_months=6,
                          minimum_train_months=12, minimum_rows=800,
                          after_prediction=None):
    """Native matured clock with lazy sequence callback, daily forecasts.

    fit_model(train_sequences, valid_sequences, training_feature_rows) returns
    predict(live_sequences). Training-only normalizer rows include eligible
    feature observations even when their target is unknown. History before
    train/validation starts is permitted, but no sequence reads after its row.
    Source DK_L missing-row fill is deliberately not used: context eligibility
    never depends on an as-yet-unknown future label. See companion contract.
    """
    _calendar(index); codes = pd.Index(codes)
    if (not isinstance(features, np.ndarray) or features.shape != (len(index),len(codes),len(feature_names))
        or not np.issubdtype(features.dtype,np.floating) or not codes.is_unique
        or len(set(feature_names)) != len(feature_names) or len(feature_names)<2
        or np.isinf(features).any() or type(steps) is not int or steps<1):
        raise ValueError('Named exact daily tensor axes and positive sequence length required')
    for frame in [eligible,labels]:
        if not isinstance(frame,pd.DataFrame) or not frame.index.equals(index) or not frame.columns.equals(codes):
            raise ValueError('Exact daily frame axes required')
    if eligible.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in eligible.dtypes):
        raise ValueError('Known Boolean eligibility required')
    for dates in [evaluation_dates,refit_dates]:
        if (not isinstance(dates,pd.DatetimeIndex) or dates.empty or dates.tz is not None
            or not dates.is_unique or not dates.is_monotonic_increasing or not dates.isin(index).all()):
            raise ValueError('Explicit observed ordered evaluation/refit dates required')
    if (not refit_dates.isin(evaluation_dates).all() or refit_dates[0]!=evaluation_dates[0]
        or type(minimum_rows) is not int or minimum_rows<1 or not callable(fit_model)
        or (after_prediction is not None and not callable(after_prediction))):
        raise ValueError('Observed first refit, positive sample count and callbacks required')
    scores=pd.DataFrame(np.nan,index=evaluation_dates,columns=codes); fits=[]; daily=[]; model=None
    def pack(dates, targets=True):
        pos=index.get_indexer(dates)
        allowed=eligible.loc[dates].to_numpy() & np.isfinite(features[pos]).any(axis=2)
        allowed[pos<steps-1,:]=False
        yy=labels.loc[dates].to_numpy(dtype=float)
        if targets:allowed &= np.isfinite(yy)
        a,b=np.nonzero(allowed); coordinates=np.column_stack([pos[a],b])
        if not len(coordinates):raise ValueError('No known full-length sequences; no fallback')
        if targets:return SessionSequences(features,coordinates,steps,yy[a,b])
        return features[coordinates[:,0],coordinates[:,1],:]
    for day in evaluation_dates:
        if day in refit_dates:
            split=matured_session_split(index,label_ends,day,window=window,
                validation_months=validation_months,minimum_train_months=minimum_train_months)
            if split is None:raise ValueError('Insufficient matured sequence history; no fallback')
            train=pack(split.train); valid=pack(split.valid); normalizer=pack(split.train,False)
            if min(len(train),len(valid))<minimum_rows:raise ValueError('Insufficient known train/validation sequences')
            model=fit_model(train,valid,normalizer)
            if not callable(getattr(model,'predict',None)):raise ValueError('Statistical sequence predictor required')
            model_day=day
            fits.append(dict(decision=str(day.date()),train_first=str(split.train[0].date()),train_last=str(split.train[-1].date()),
                valid_first=str(split.valid[0].date()),valid_last=str(split.valid[-1].date()),
                training_sessions=len(split.train),validation_sessions=len(split.valid),training_rows=len(train),validation_rows=len(valid),
                normalizer_rows=len(normalizer),purged_sessions=[str(d.date()) for d in split.purged],
                latest_training_label_end=str(label_ends.reindex(split.train).max().date()),
                latest_validation_label_end=str(label_ends.reindex(split.valid).max().date()),
                **{k+'_sha256':array_digest(v) for k,v in dict(train_coordinates=train.coordinates,train_y=train.targets,
                   valid_coordinates=valid.coordinates,valid_y=valid.targets,normalizer_x=normalizer).items()}))
        position=index.get_loc(day)
        known=eligible.loc[day].to_numpy() & np.isfinite(features[position]).any(axis=1)
        if position<steps-1 or known.sum()<2:raise ValueError('Insufficient observed live sequences')
        columns=np.flatnonzero(known); coordinates=np.column_stack([np.full(len(columns),position),columns])
        live=SessionSequences(features,coordinates,steps)
        prediction=np.asarray(model.predict(live),dtype=float)
        if prediction.shape!=(len(live),) or not np.isfinite(prediction).all():raise ValueError('One finite forecast per live sequence required')
        if np.ptp(prediction)<=1e-12:raise ValueError('Degenerate sequence forecast; no alphabetical fallback')
        scores.loc[day,codes[known]]=prediction
        row=dict(decision=str(day.date()),model_decision=str(model_day.date()),live_assets=len(live),
            first_context=str(index[position-steps+1].date()),last_context=str(day.date()),
            live_coordinates_sha256=array_digest(coordinates),prediction_sha256=array_digest(prediction))
        daily.append(row)
        if after_prediction is not None:after_prediction(day,scores.loc[day].copy(),row,fits)
    return dict(scores=scores,fit_records=fits,daily_records=daily,feature_names=list(feature_names),steps=steps)
