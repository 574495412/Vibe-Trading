"""Source two-state MarkovRegression endpoint classification; no account math."""
import warnings
import numpy as np
import pandas as pd
from statsmodels.tsa.regime_switching.markov_regression import MarkovRegression

CLOSE_COUNT=756
PARAMETERS=['p[0->0]','p[1->0]','const[0]','const[1]','sigma2[0]','sigma2[1]']


def markov_endpoint(close):
    """Fit only this completed756close window and use its last posterior.

    Source constructor/default BFGS/EM starts retained. The numerical iteration
    ceiling is prospectively raised to1000; no restarts or parameter search.
    A failed convergence or invalid source state0=low-variance interpretation
    is unknown, never an invented risk-off state or relabeled successful fit.
    """
    if not isinstance(close,pd.Series) or len(close)!=CLOSE_COUNT:
        raise ValueError('Exactly756 completed daily closes required')
    if not isinstance(close.index,pd.DatetimeIndex) or close.index.tz is not None or not close.index.is_unique or not close.index.is_monotonic_increasing:
        raise ValueError('Unique ordered naive daily close dates required')
    values=close.to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values<=0).any():raise ValueError('Observed finite positive daily closes required')
    returns=close.pct_change(fill_method=None).iloc[1:]
    with warnings.catch_warnings(record=True)as caught:
        warnings.simplefilter('always')
        fitted=MarkovRegression(returns,k_regimes=2,switching_variance=True).fit(maxiter=1000,disp=False)
    params=fitted.params
    if list(params.index)!=PARAMETERS:raise ValueError('Pinned two-state parameter identity required')
    numeric=params.to_numpy(dtype=float);filtered=np.asarray(fitted.filtered_marginal_probabilities)[-1]
    smoothed=np.asarray(fitted.smoothed_marginal_probabilities)[-1]
    if not bool(fitted.mle_retvals.get('converged',False)):raise ValueError('UNKNOWN_MARKOV_OPTIMIZER_NOT_CONVERGED')
    if not np.isfinite(numeric).all() or not np.isfinite(fitted.llf):raise ValueError('UNKNOWN_MARKOV_NONFINITE_FIT')
    if not(0<numeric[0]<1 and 0<numeric[1]<1 and 0<numeric[4]<numeric[5]):
        raise ValueError('UNKNOWN_MARKOV_SOURCE_STATE0_NOT_DISTINCT_LOW_VARIANCE')
    if not np.isfinite(filtered).all() or (filtered < -1e-10).any() or (filtered > 1+1e-10).any() or abs(filtered.sum()-1)>1e-10:
        raise ValueError('UNKNOWN_MARKOV_POSTERIOR')
    if not np.allclose(filtered,smoothed,rtol=0,atol=1e-10):raise ValueError('Endpoint smoothing must equal endpoint filtering')
    return dict(window_start=str(close.index[0].date()),window_end=str(close.index[-1].date()),
        closes=756,return_observations=755,parameters={k:float(v)for k,v in params.items()},
        filtered_last=[float(v)for v in filtered],smoothed_last=[float(v)for v in smoothed],
        risk_on=bool(np.argmax(smoothed)==0),log_likelihood=float(fitted.llf),
        posterior_range_roundoff=float(max(0.,filtered.max()-1,-filtered.min())),
        converged=True,optimizer_calls=int(fitted.mle_retvals.get('fcalls',0)),
        warnings=[dict(category=w.category.__name__,message=str(w.message))for w in caught])
