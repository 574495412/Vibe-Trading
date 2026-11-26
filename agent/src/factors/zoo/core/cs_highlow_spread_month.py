"""Source positive high-low spread characteristic, not actual quoted spreads."""
import numpy as np
__alpha_meta__={
    'id':'core_cs_highlow_spread_month','nickname':'CorwinSchultz monthly spread',
    'theme':['liquidity','microstructure'],'formula_latex':r'\operatorname{Mean}_{m}\max(2\tanh(\alpha_t/2),0)',
    'columns_required':['close'],'extras_required':['cs_highlow_spread_month'],
    'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,'decay_horizon':21,'stage':'research',
    'notes':'Positive Sign from pinned OpenSourceAP BidAskSpread/SignalDoc@9f053398c4995651d822e90d81526d0644c6f3e5;source quality2_fair. '
            'Native corwin_schultz_spread loader owns additive overnight range adjustment,nonnegative daily clamping and>=12pair monthly means. '
            'Local strict observed-bar public-data adaptation:bad/stale bars unknown,no CRSP quote flags/range imputation;known event-month exclusion. '
            'Not original Fitch quote replication,EDGE formula,an observed bid/ask,cost override,capacity or a funded strategy.'
}
def compute(panel):
    value=panel['cs_highlow_spread_month'];close=panel['close']
    return value.where(np.isfinite(value)&value.ge(0)&np.isfinite(close)&close.gt(0))
