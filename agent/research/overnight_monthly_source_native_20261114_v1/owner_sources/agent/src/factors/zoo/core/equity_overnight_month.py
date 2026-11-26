"""Positive previous-complete-month overnight characteristic, research only.

Source: Lou, Polk and Skouras (2019), Section3/Table1PanelA. Inputs use a
declared local price-only/provider-open adaptation, not CRSP/TAQ replication.
"""
import numpy as np
import pandas as pd

__alpha_meta__={
    'id':'core_equity_overnight_month',
    'nickname':'完整月隔夜收益分量',
    'theme':['momentum'],
    'formula_latex':r'\prod_{s\in month(t)}[(P_s/P_{s-1})/(C_s/O_s)]-1',
    'columns_required':['close'],
    'extras_required':['overnight_monthly_return','selection_eligible'],
    'universe':['equity_us'],
    'frequency':['1M'],
    'min_warmup_bars':1,
    'decay_horizon':21,
    'stage':'research',
    'notes':'Positive complete calendar-month overnight price return. Native monthly input admission owns '
        'complete XNYS sessions, same-day OHLC units, previous price and existing identity boundaries. '
        'No missing-open zero/roll, no cash dividends, no 21-session approximation or skip month. '
        'Research characteristic only;not executable pure-overnight profits or source long-short replication.',
}


def compute(panel):
    eligible=panel['selection_eligible']
    if eligible.isna().any().any()or not all(pd.api.types.is_bool_dtype(t)for t in eligible.dtypes):
        raise ValueError('Boolean as-of eligibility required')
    value=panel['overnight_monthly_return']
    return value.where(np.isfinite(value)&eligible)
