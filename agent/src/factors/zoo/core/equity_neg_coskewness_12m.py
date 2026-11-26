"""Research: negative daily log-return coskewness, ACX trailing year."""
import numpy as np

__alpha_meta__={
    'id':'core_equity_neg_coskewness_12m',
    'nickname':'Negative trailing-year daily market coskewness',
    'theme':['volatility'],
    'formula_latex':r'-E[\tilde r_i\tilde r_m^2]/(\sqrt{E[\tilde r_i^2]}E[\tilde r_m^2])',
    'columns_required':['close'],
    'extras_required':['coskew_cross','coskew_stock_second','coskew_market_second'],
    'universe':['equity_us'],
    'frequency':['1M'],
    'min_warmup_bars':0,
    'decay_horizon':252,
    'stage':'research',
    'notes':'Native coskew_inputs supplies completed trailing12 calendar months of daily log excess returns; '
        'both stock and market demeaned on identical full XNYS grid. '
        'Negative source Sign follows OpenSourceAP CoskewACX/Ang-Chen-Xing2006. '
        'Strict full coverage replaces <=5 missing-source allowance. '
        'Publisher stock histories and French market proxy, not CRSP return or original portfolio replication. '
        'Coskewness is unbounded; do not clip to correlation bounds. Risk premium is not a defensive guarantee.'
}


def compute(panel):
    cross=panel['coskew_cross'];stock=panel['coskew_stock_second'];market=panel['coskew_market_second']
    valid=(np.isfinite(cross)&np.isfinite(stock)&np.isfinite(market)&stock.gt(1e-24)&market.gt(1e-24)
           &np.isfinite(panel['close'])&panel['close'].gt(0))
    return (-cross/(stock.where(stock.gt(0)).pow(.5)*market.where(market.gt(0)))).where(valid)
