"""Negative nominal per-share log price,not a financial valuation ratio."""
import numpy as np

__alpha_meta__={
    'id':'core_neg_log_nominal_price','nickname':'名义每股价格负对数',
    'theme':['value'],'formula_latex':r'-\log(|P_{nominal}|)',
    'columns_required':['close'],'universe':['equity_us'],'frequency':['1d'],
    'decay_horizon':21,'min_warmup_bars':0,'stage':'research',
    'notes':'Pinned OpenSourceAP Price rawlog abs(prc) with SignalDoc negative direction. '
        'The input owner must supply original unadjusted nominal USD close,not a split-adjusted '
        'risk index or a valuation multiple. abs preserves the source signed CRSP quote '
        'convention;current public-quote admission only accepts positive finite prices. '
        'Zero/nonfinite values remain unknown. Stock splits change this per-share '
        'characteristic even without changed firm value;it is not sales/price or earnings yield. '
        'Fixed2022US495/42monthly decisions differ from original CRSP sample/regression; '
        'source share/exchange codes are not certified by local identities. Research only.'
}

def compute(panel):
    value=panel['close'].astype(float).abs()
    return -np.log(value.where(np.isfinite(value)&value.gt(0)))
