"""Negative previous-month daily residual volatility for equity research."""
import numpy as np

__alpha_meta__ = {
    'id': 'core_equity_residual_volatility_monthly',
    'nickname': '上月低残差波动',
    'theme': ['volatility'],
    'formula_latex': r'-\sqrt{s^2(r_i)-s^2(\hat r_i)}',
    'columns_required': ['close'],
    'extras_required': ['prior_total_variance','prior_explained_variance'],
    'universe': ['equity_us','equity_hk'],
    'frequency': ['1M'],
    'decay_horizon': 21,
    'min_warmup_bars': 2,
    'stage': 'research',
    'notes': (
        'Use the native monthly_volatility_inputs adapter. The moment inputs contain only '
        'the previous complete calendar month. With the intercept, OLS residual sample '
        'variance equals total minus explained variance. US fits FF3 on excess returns. '
        'HK fits the local ETF return on HKD stock returns. Singular fits, incomplete '
        'windows and impossible variance decompositions remain unknown. Current data '
        'vintage and the HK single-factor proxy limit comparison with the published study.'
    ),
}


def compute(panel):
    total = panel['prior_total_variance']
    explained = panel['prior_explained_variance']
    remaining = total - explained
    # Only allow cancellation within a few ulps of the underlying variance.
    tolerance = 16 * np.finfo(float).eps * total
    valid = (np.isfinite(total) & np.isfinite(explained) & total.ge(0) & explained.ge(0)
             & remaining.ge(-tolerance) & np.isfinite(panel['close']) & panel['close'].gt(0))
    return -np.sqrt(remaining.where(valid).clip(lower=0))
