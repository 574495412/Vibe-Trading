"""Past-matured-label ridge weights for the native explicit-combination interface.

This module estimates signal weights only. It never sizes, fills or values a
portfolio. Unknown raw filing observations remain unknown in source artifacts;
zero here is a disclosed centered model-feature imputation plus an indicator.
"""
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from src.quantlib.combination import combine_factors

ALPHA158=['qlib158_roc20','qlib158_roc60','qlib158_ma20','qlib158_std20','qlib158_std60','qlib158_wvma20','qlib158_vma20','qlib158_corr20','qlib158_cord20']
ECONOMIC=['momentum','acceleration','filing']+ALPHA158
MISSING=['filing']+ALPHA158
NAMES=ECONOMIC+[name+'_missing' for name in MISSING]


def forecast(raw,baseline,labels,label_ends,*,window=24,min_months=12,alpha=.05):
    dates=baseline.index;columns=baseline.columns
    if not isinstance(dates,pd.DatetimeIndex) or not dates.is_unique or not dates.is_monotonic_increasing:
        raise ValueError('Ordered unique decision dates required')
    if not label_ends.index.equals(dates) or not labels.index.equals(dates) or not labels.columns.equals(columns):
        raise ValueError('Exact decision/asset alignment required')
    if label_ends.isna().any() or not (label_ends.to_numpy()>dates.to_numpy()).all():
        raise ValueError('Each label must end strictly after its feature decision')
    if window<min_months or min_months<2 or not alpha>0:
        raise ValueError('Valid fixed training window and positive shrinkage required')
    if set(raw)!=set(ECONOMIC):
        raise ValueError("Exact frozen economic features required")
    for name in ECONOMIC:
        if not raw[name].index.equals(dates) or not raw[name].columns.equals(columns):
            raise ValueError('Raw feature axes must match baseline')
    eligible=baseline.notna()
    ranks={name:frame.where(eligible).rank(axis=1,pct=True)-.5 for name,frame in raw.items()}
    features={name:(ranks[name].fillna(0.) if name in MISSING else ranks[name]).where(eligible) for name in ECONOMIC}
    features.update({name+'_missing':raw[name].isna().astype(float).where(eligible) for name in MISSING})
    if any(not f.notna().equals(eligible) for f in features.values()):
        raise ValueError('Model eligibility must equal the original full-composite eligibility')
    targets=labels.rank(axis=1,pct=True)-.5
    weights=pd.DataFrame(np.nan,index=dates,columns=NAMES)
    records=[];maximum_coefficient_error=0.
    for date in dates:
        history=dates[(dates<date)&label_ends.le(date).to_numpy()][-window:]
        history=[d for d in history if (eligible.loc[d]&targets.loc[d].notna()).sum()>=5]
        if len(history)<min_months:
            records.append(dict(decision=str(date.date()),mode='original_fallback',matured_months=len(history)))
            continue
        xs=[];ys=[];cells=[]
        for d in history:
            valid=eligible.loc[d]&targets.loc[d].notna()
            xs.append(np.column_stack([features[n].loc[d,valid].to_numpy() for n in NAMES]))
            ys.append(targets.loc[d,valid].to_numpy());cells.append(int(valid.sum()))
        x=np.concatenate(xs);y=np.concatenate(ys)
        model=Ridge(alpha=alpha,fit_intercept=False,solver='svd').fit(x,y)
        reference=np.linalg.solve(x.T@x+alpha*np.eye(len(NAMES)),x.T@y)
        err=float(np.max(np.abs(reference-model.coef_)))
        maximum_coefficient_error=max(maximum_coefficient_error,err)
        assert err<1e-10
        if not np.isfinite(model.coef_).all() or np.abs(model.coef_).sum()<=1e-12:
            raise ValueError('Degenerate learned weights are not a valid signal')
        weights.loc[date]=model.coef_
        records.append(dict(decision=str(date.date()),mode='ridge',matured_months=len(history),
            first_training_decision=str(history[0].date()),last_training_decision=str(history[-1].date()),
            latest_training_label_end=str(label_ends.loc[history].max().date()),training_cells=len(y),
            cells_by_month=cells,coefficients=dict(zip(NAMES,model.coef_.tolist())),coefficient_scalar_error=err))
    fitted=weights.notna().all(axis=1)
    # Explicit tables hold sparse rebalance rows forward; give a finite temporary
    # placeholder before warmup, then replace that prefix with original scores.
    supplied=weights.copy();supplied.loc[~fitted]=[1.]+[0.]*(len(NAMES)-1)
    combined=combine_factors(features,method='explicit',weights=supplied,standardize=False).composite
    # The native union operation can drop regular-index frequency metadata.
    # Restore caller axes; this changes no score or fitted coefficient.
    combined.index=baseline.index.copy();combined.columns=baseline.columns.copy()
    combined.loc[~fitted]=baseline.loc[~fitted]
    pd.testing.assert_frame_equal(combined.notna(),eligible)
    return dict(scores=combined,weights=weights,features=features,records=records,
        fitted=fitted,maximum_coefficient_error=maximum_coefficient_error)
