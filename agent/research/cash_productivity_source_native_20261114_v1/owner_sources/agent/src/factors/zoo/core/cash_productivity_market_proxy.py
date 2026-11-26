"""Source-negative annual cash productivity with a reported-share market proxy."""
import numpy as np

__alpha_meta__={
    'id':'core_cash_productivity_market_proxy',
    'nickname':'现金生产率：披露股数市值代理',
    'theme':['value','quality'],
    'formula_latex':r'-(ME_{reported\ shares,nominal\ price}-AT_{annual})/CHE_{annual}',
    'columns_required':['fund:annual_total_assets','fund:annual_cash_shortterm_investments','fund:reported_market_proxy'],
    'universe':['equity_us'],'frequency':['1d'],'decay_horizon':21,'min_warmup_bars':0,'stage':'research',
    'notes':'Negative CashProd arithmetic from pinned OpenSourceAP9f053398 source;not original paper portfolio replication. '
        'Annual selected SECUSD point Assets and literal cash+shortterm investments or two explicit disjoint components;missing investments never zero. '
        'Native sec_cash_productivity owns filing/period/value admission;industry_peer_inputs owns unchanged dated reported-share/nominal-price proxy rules. '
        'Reported-share proxy is not contemporaneous permco aggregate equity;cash denominators must be positive,assets positive,cash<=assets. '
        'No winsorization,manual sign rescue,debt term,current cash-only proxy or source portfolio return inheritance.'
}

def compute(panel):
    assets=panel['fund:annual_total_assets'].astype(float)
    cash=panel['fund:annual_cash_shortterm_investments'].astype(float)
    cap=panel['fund:reported_market_proxy'].astype(float)
    if not(assets.index.equals(cash.index)and assets.index.equals(cap.index)
           and assets.columns.equals(cash.columns)and assets.columns.equals(cap.columns)):
        raise ValueError('Cash productivity inputs must have identical axes')
    good=np.isfinite(assets)&np.isfinite(cash)&np.isfinite(cap)&assets.gt(0)&cash.gt(0)&cash.le(assets)&cap.gt(0)
    with np.errstate(over='ignore',divide='ignore',invalid='ignore'):
        result=-(cap.where(good)-assets.where(good))/cash.where(good)
    return result.where(np.isfinite(result))
