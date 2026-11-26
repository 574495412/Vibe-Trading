"""Research-only reported-capex branch of source grcapx, not its PPE proxy."""
import numpy as np

__alpha_meta__={
    'id':'core_neg_capex_growth_2y','nickname':'两财政年报告资本开支负增长',
    'theme':['growth'],'formula_latex':r'-(CAPEX_t/CAPEX_{t-2}-1)',
    'columns_required':['fund:annual_reported_capex'],
    'extras_required':['fund:reported_capex_lag2y'],
    'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,
    'decay_horizon':252,'stage':'research',
    'notes':'Pinned OpenSourceAP grcapx negative direction. Native sec_capex_growth owns '
        'literal reported USD cash-flow capex and three exact consecutive annual periods '
        'in one selected accession. Local SEC comparative-year adaptation, not24month '
        'Compustat point-in-time snapshots or source12monthJune long-short portfolios. '
        'No PPE fallback, inferred0, calendar-year guess or old-filing rescue. '
        'Current zero is real;lag2 must be positive. Historical firstseen uncertified.',
}


def compute(panel):
    current=panel['fund:annual_reported_capex'];past=panel['fund:reported_capex_lag2y']
    valid=np.isfinite(current)&np.isfinite(past)&current.ge(0)&past.gt(0)
    return (-(current/past.where(past.gt(0))-1)).replace([np.inf,-np.inf],np.nan).where(valid)
