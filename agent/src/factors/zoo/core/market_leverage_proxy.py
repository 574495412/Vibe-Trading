"""Source-positive market leverage using literal liabilities/reported-share MVE."""
import numpy as np

__alpha_meta__={
    'id':'core_market_leverage_proxy','nickname':'总负债／披露股数市值代理',
    'theme':['value','leverage'],
    'formula_latex':r'LT_{annual}/ME_{reported\ shares,nominal\ price}',
    'columns_required':['fund:annual_total_liabilities','fund:reported_market_proxy'],
    'universe':['equity_us'],'frequency':['1d'],'decay_horizon':21,'min_warmup_bars':0,'stage':'research',
    'notes':'Positive pinned OpenSourceAP Leverage arithmetic;Bhandari1988 source card,not original controlled regression or source portfolio replication. '
        'Native sec_market_leverage admits literal selected annualUSDpoint Liabilities,including explicitzero;no debt-subtag/Assets-minus-Equity proxy. '
        'Existing native industry_peer_inputs admits dated reported-share nominal-price proxy;not exact current permco aggregate market equity. '
        'Corporate leverage predictor does not authorize account leverage,shorts or orders. Missing liabilities remain UNKNOWN;no sign/window rescue.'
}

def compute(panel):
    liabilities=panel['fund:annual_total_liabilities'].astype(float);cap=panel['fund:reported_market_proxy'].astype(float)
    if not(liabilities.index.equals(cap.index)and liabilities.columns.equals(cap.columns)):
        raise ValueError('Market leverage inputs must have identical axes')
    good=np.isfinite(liabilities)&liabilities.ge(0)&np.isfinite(cap)&cap.gt(0)
    with np.errstate(over='ignore',divide='ignore',invalid='ignore'):
        result=liabilities.where(good)/cap.where(good)
    return result.where(np.isfinite(result))
