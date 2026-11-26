"""Pinned ChEQ negative positive-equity ratio on conditional SEC common data."""
import numpy as np

__alpha_meta__={
    'id':'core_neg_common_equity_growth_1y','nickname':'账面普通股权益同比倍数（负向）',
    'theme':['growth'],
    'formula_latex':r'-CEQ_{m}/CEQ_{m-12},\quad CEQ_m>0,\ CEQ_{m-12}>0',
    'columns_required':['fund:conditional_common_equity','fund:conditional_common_equity_lag12m'],
    'universe':['equity_us'],'frequency':['1d'],'decay_horizon':252,'min_warmup_bars':0,'stage':'research',
    'notes':'Pinned OpenSourceAP ChEQ/LockwoodPrombutr2010 ratio with SignalDoc negative direction;no subtract1. '
        'Both positive,current and exact12calendar-month prior asof equity,not current-report comparative values. '
        'Native sec_common_equity owns latest-year/version,acceptance+1h,550day age,same-filing literal common '
        'or parent permanent equity with explicit0issued preferred shares and0preferred par. '
        'Missing preferred neverzero;parent-with-NCI and nonzero par subtraction unsupported. '
        'This is a local conditional-common-equity data adaptation,not historical Compustat CEQ/firstseen certification. '
        'Fixed2022US495/monthly labels/holdings differ from source June12month portfolio. '
        'Related to financing/accounting growth,not automatically an independent mechanism or validated alpha.'
}


def compute(panel):
    current=panel['fund:conditional_common_equity'].astype(float)
    prior=panel['fund:conditional_common_equity_lag12m'].astype(float)
    value=-current.div(prior.where(prior.gt(0)))
    return value.where(np.isfinite(current)&current.gt(0)&np.isfinite(prior)&prior.gt(0)&np.isfinite(value))
