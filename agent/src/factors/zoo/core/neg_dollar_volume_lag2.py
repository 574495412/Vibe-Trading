"""Source negative two-calendar-month-lag nominal dollar-volume characteristic."""
import numpy as np

__alpha_meta__={
    'id':'core_neg_dollar_volume_lag2','nickname':'Negative lag2 monthly dollar volume',
    'theme':['liquidity','volume'],'formula_latex':r'-\log(V_{m-2}|P_{m-2}|)',
    'columns_required':['close'],'extras_required':['monthly_dollar_volume_lag2'],
    'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,'decay_horizon':21,'stage':'research',
    'notes':'Pinned OpenSourceAP DolVol@9f053398c4995651d822e90d81526d0644c6f3e5,negative SignalDoc direction. '
            'Native monthly_dollar_volume input requires complete source-month XNYS nominal prices/share volumes and known action mask. '
            'Monthly sum volume times monthend price,not sum daily dollar volumes. Full original paper unread;public fixed-universe adaptation,not CRSP replication. '
            'One quote currency;common volume-unit factor only shifts the log. Not observed spreads,capacity or execution costs.'
}

def compute(panel):
    amount=panel['monthly_dollar_volume_lag2'];close=panel['close']
    return -np.log(amount.where(np.isfinite(amount)&amount.gt(0)&np.isfinite(close)&close.gt(0)))
