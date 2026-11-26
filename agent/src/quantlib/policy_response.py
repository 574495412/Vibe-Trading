"""Native joint-observation OLS for raw policy-response exposures, no portfolio."""
import numpy as np
import pandas as pd


def fit_policy_response_betas(shocks, responses, *, min_observations=24):
    """Per-stock intercept/slope on a caller-admitted fixed event window.

    Missing rows are not replaced by older events. All fitted rows must have
    completed before the caller's exposure cutoff. Units follow input shock
    percentage points and response log returns. Small/degenerate samples remain
    unknown; no zero-beta imputation, regularization or sign change.
    """
    if (not isinstance(responses, pd.DataFrame) or not responses.index.is_unique
            or not responses.columns.is_unique or isinstance(min_observations, bool)
            or not isinstance(min_observations, int) or min_observations < 2):
        raise ValueError('Unique response axes and at least two observations required')
    x=np.asarray(shocks, dtype=float)
    y=responses.to_numpy(dtype=float)
    if x.ndim != 1 or len(x) != len(responses):
        raise ValueError('Exactly aligned shock and response rows required')
    valid=np.isfinite(x[:, None]) & np.isfinite(y)
    n=valid.sum(axis=0)
    denominator=np.where(n>0,n,np.nan)
    xm=np.where(valid,x[:,None],0.).sum(axis=0)/denominator
    ym=np.where(valid,y,0.).sum(axis=0)/denominator
    dx=np.where(valid,x[:,None]-xm,0.)
    dy=np.where(valid,y-ym,0.)
    sxx=np.sum(dx*dx,axis=0)
    admitted=(n>=min_observations)&(sxx>1e-12)
    beta=np.divide(np.sum(dx*dy,axis=0),sxx,out=np.full(len(responses.columns),np.nan),where=admitted)
    intercept=np.where(admitted,ym-beta*xm,np.nan)
    return pd.DataFrame(dict(beta=beta,intercept=intercept,n=n,shock_sumsq=sxx),index=responses.columns)
