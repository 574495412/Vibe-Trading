"""Negative stock VIX-shock exposure, research-stage local lagged adaptation."""
import numpy as np
import pandas as pd

__alpha_meta__ = {
    'id': 'core_equity_neg_vix_beta_20',
    'nickname': '滞后个股波动率冲击暴露',
    'theme': ['volatility'],
    'formula_latex': r'-\widehat{\beta}_{VIX};\ r_i-r_f=a+b_m MktRF+b_v\Delta VIX+e',
    'columns_required': ['close'],
    'extras_required': ['lagged_vix_beta', 'selection_eligible'],
    'universe': ['equity_us'], 'frequency': ['1M'], 'min_warmup_bars': 1,
    'decay_horizon': 21, 'stage': 'research',
    'notes': 'Pinned OpenSourceAP betaVIX negative direction; 20-session/min15/intercept. '
        'Native input owns previous-calendar-month endpoint, absolute VIX-point changes, '
        'French market/RF, current-vintage counterfactual publication and unknowns. '
        'Price-only/fixed-pool local adaptation, not paper portfolio or historical feed replication.',
}


def compute(panel):
    eligible = panel['selection_eligible']
    if eligible.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in eligible.dtypes):
        raise ValueError('Boolean as-of eligibility required')
    beta = panel['lagged_vix_beta']
    return (-beta).where(eligible & np.isfinite(beta))
