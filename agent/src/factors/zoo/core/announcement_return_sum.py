"""Pinned four-day arithmetic announcement-return kernel on admitted inputs."""
import numpy as np

__alpha_meta__ = {
    'id':'core_announcement_return_sum',
    'nickname':'SEC公告四日算术市场调整收益',
    'theme':['momentum'],
    'formula_latex':r'\sum_{d=-2}^{1} r_{i,d}-\sum_{d=-2}^{1}(MktRF_d+RF_d)',
    'columns_required':['close'],
    'extras_required':['announcement_stock_return_sum','announcement_market_return_sum'],
    'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,
    'decay_horizon':21,'stage':'research',
    'notes':'Pinned OpenSourceAP9f053ZZ2AnnouncementReturn executed kernel, not conflicting three-day/comment or SignalDoc[-1,+2]/RF sign. Local SEC2.02 acceptance date and price-only returns differ from CompustatRDQ/CRSP total returns; exact completed four returns and causal six calendar month lags require native admission. Variant of existing filing response, not independent new event class or consensus surprise. Registry definition is not accepted alpha.',
}


def compute(panel):
    stock=panel['announcement_stock_return_sum'];market=panel['announcement_market_return_sum']
    return stock.sub(market).where(np.isfinite(stock)&np.isfinite(market)).replace([np.inf,-np.inf],np.nan)
