"""Research D1: annual daily price delay, Hou-Moskowitz / OpenSourceAP."""
import numpy as np

__alpha_meta__={
    'id':'core_equity_price_delay',
    'nickname':'Annual daily market-response price delay D1',
    'theme':['microstructure','liquidity'],
    'formula_latex':r'1-R^2_{market}/R^2_{market+4lags}',
    'columns_required':['close'],
    'extras_required':['delay_r2_restricted','delay_r2_full'],
    'universe':['equity_us'],
    'frequency':['1M'],
    'min_warmup_bars':0,
    'decay_horizon':252,
    'stage':'research',
    'notes':'Use native price_delay_inputs: complete July-June daily stock excess returns, '
        'intercept and contemporaneous market excess plus4 session lags; matched nested fits. '
        'First monthly decision in July uses the June fit. A missing annual fit does not '
        'carry an older value. Positive direction follows SignalDoc PriceDelayRsq. '
        'Individual-stock daily D1 reference; not the original two-stage portfolio measure, '
        'not weekly delay and not a verified CRSP portfolio replication.'
}


def compute(panel):
    a,b=panel['delay_r2_restricted'],panel['delay_r2_full']
    tol=64*np.finfo(float).eps
    valid=(np.isfinite(a)&np.isfinite(b)&a.ge(-tol)&b.gt(1e-12)&b.le(1+tol)&a.le(b+tol)
           &np.isfinite(panel['close'])&panel['close'].gt(0))
    return (1-a.clip(lower=0)/b).where(valid).clip(lower=0,upper=1)
