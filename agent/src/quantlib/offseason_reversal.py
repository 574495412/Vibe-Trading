"""Independent native arithmetic for the pinned nonannual-return lag template.

GPL reference is not imported, copied or executed. Source missing-as-zero is
not applied; only observed admitted price returns enter available-lag means.
"""
import numpy as np
import pandas as pd

OFFSEASON_LAGS = tuple(lag for lag in range(12, 60) if (lag + 1) % 12 != 0)


def offseason_components(returns):
    if (not isinstance(returns,pd.DataFrame) or returns.empty
            or not isinstance(returns.index,pd.DatetimeIndex) or returns.index.tz is not None
            or not returns.index.is_unique or not returns.index.is_monotonic_increasing
            or not returns.columns.is_unique):
        raise ValueError('Unique ordered naive monthly return panel required')
    periods=returns.index.to_period('M')
    if not periods.equals(pd.period_range(periods[0],periods[-1],freq='M')):
        raise ValueError('Consecutive calendar months required;do not compress gaps')
    values=np.asarray(returns,dtype=float)
    if np.isinf(values).any()or(np.isfinite(values)&(values<=-1)).any():
        raise ValueError('Positive-price arithmetic returns or explicit NaN required')
    total=np.zeros(values.shape);count=np.zeros(values.shape,dtype=int)
    for lag in OFFSEASON_LAGS:
        if lag>=len(returns):continue
        previous=values[:-lag];known=np.isfinite(previous)
        total[lag:]+=np.where(known,previous,0.);count[lag:]+=known
    mean=np.full(values.shape,np.nan)
    np.divide(total,count,out=mean,where=count>0)
    def frame(array):return pd.DataFrame(array,index=returns.index,columns=returns.columns)
    return dict(mean=frame(mean),available_lag_count=frame(count))


def negative_offseason_reversal(panel):
    returns=panel['offseason_monthly_return'];close=panel['close']
    for name in ['offseason_identity_clear','selection_eligible']:
        flag=panel[name]
        if (not isinstance(flag,pd.DataFrame)or not flag.index.equals(returns.index)
                or not flag.columns.equals(returns.columns)or flag.isna().any().any()
                or not all(pd.api.types.is_bool_dtype(t)for t in flag.dtypes)):
            label='eligibility'if name=='selection_eligible'else'identity clearance'
            raise ValueError('Boolean as-of '+label+' with aligned axes required')
    if not close.index.equals(returns.index)or not close.columns.equals(returns.columns):
        raise ValueError('Monthly current-price axes must align')
    score=-offseason_components(returns)['mean']
    return score.where(panel['selection_eligible']&panel['offseason_identity_clear']
                       &np.isfinite(close)&close.gt(0))
