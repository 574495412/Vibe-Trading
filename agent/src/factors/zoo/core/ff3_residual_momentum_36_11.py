"""Monthly endpoint-residual momentum under an explicitly lagged FF3 contract.

Independent implementation of the mathematical procedure read in OpenSourceAP
9f053398c4995651d822e90d81526d0644c6f3e5; no upstream source copied/executed.
The paper's long-short returns and constituent/data pipeline are not reproduced.
"""
import numpy as np
import pandas as pd

__alpha_meta__ = {
    'id': 'core_ff3_residual_momentum_36_11',
    'nickname': 'FF3 月频端点残差动量 36／11',
    'theme': ['momentum'],
    'formula_latex': r'\tilde y_t=r_{t-1}-RF_{t-1},\ \tilde X_t=(1,MKT_{t-1},SMB_{t-1},HML_{t-1});\ \hat b_t=OLS_{36}(\tilde y,\tilde X),\ e_t=\tilde y_t-\tilde X_t\hat b_t,\ S_t=mean_{11}(e)/sd_{11}(e)',
    'columns_required': ['close'],
    'extras_required': ['prior_month_excess_return', 'prior_month_mktrf', 'prior_month_smb', 'prior_month_hml'],
    'universe': ['equity_us'],
    'frequency': ['1M'],
    'decay_horizon': 21,
    'min_warmup_bars': 46,
    'stage': 'research',
    'notes': 'Monthly input rows must be consecutive calendar months. Extras at month t must contain only month t-1 excess stock return and French market/size/value decimal returns, available by decision time; use native monthly_ff3_inputs adapter. Each36month OLS includes an intercept and retains only its final residual; final score is mean/sample sd of11 successive endpoint residuals. Missing or singular windows remain unknown, no row compression or filling. This requires46 complete lagged months. Different from existing daily single-market-beta proxy and from fitting one current beta vector to all11 formation observations. Calendar-complete adaptation of pinned OpenSourceAP, not exact CRSP/paper portfolio reproduction. Current French vintage/publication model is not historical dissemination certification.',
}

FIELDS = ('prior_month_excess_return','prior_month_mktrf','prior_month_smb','prior_month_hml')

def endpoint_residuals(panel):
    """Return the final in-window OLS error, never a future-fitted error."""
    close=panel['close']
    if not isinstance(close,pd.DataFrame) or not isinstance(close.index,pd.DatetimeIndex):
        raise ValueError('Monthly close must have a DatetimeIndex')
    periods=close.index.tz_localize(None).to_period('M')
    if (not close.index.is_unique or not close.index.is_monotonic_increasing
            or not close.columns.is_unique or not periods.is_unique
            or (len(periods)>1 and not np.all(np.diff(periods.asi8)==1))):
        raise ValueError('Require unique increasing consecutive calendar months and assets')
    values=[]
    for name in FIELDS:
        frame=panel[name]
        if not isinstance(frame,pd.DataFrame) or not frame.index.equals(close.index) or not frame.columns.equals(close.columns):
            raise ValueError('FF3 inputs require identical index and columns')
        values.append(frame.to_numpy(dtype=float))
    y=values[0];predictors=np.stack(values[1:],axis=-1)
    residual=np.full(y.shape,np.nan)
    for column in range(y.shape[1]):
        for end in range(35,len(y)):
            dependent=y[end-35:end+1,column];factors=predictors[end-35:end+1,column,:]
            if not np.isfinite(dependent).all() or not np.isfinite(factors).all():continue
            design=np.column_stack([np.ones(36),factors])
            beta,_,rank,singular=np.linalg.lstsq(design,dependent,rcond=None)
            if rank!=4 or singular[-1]<=0 or singular[0]/singular[-1]>1e10:continue
            residual[end,column]=dependent[-1]-design[-1]@beta
    return pd.DataFrame(residual,index=close.index,columns=close.columns)

def compute(panel):
    residual=endpoint_residuals(panel)
    window=residual.rolling(11,min_periods=11)
    sd=window.std(ddof=1)
    score=window.mean().div(sd.where(sd>1e-12))
    return score.replace([np.inf,-np.inf],np.nan).where(np.isfinite(panel['close'])&panel['close'].gt(0))
