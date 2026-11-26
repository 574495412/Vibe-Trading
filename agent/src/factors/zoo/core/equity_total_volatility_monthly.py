"""Same-window total volatility control for equity residual volatility."""
import numpy as np

__alpha_meta__ = {
    'id': 'core_equity_total_volatility_monthly',
    'nickname': '上月低总波动',
    'theme': ['volatility'],
    'formula_latex': r'-\sqrt{s^2(r_i)}',
    'columns_required': ['close'],
    'extras_required': ['prior_total_variance'],
    'universe': ['equity_us','equity_hk'],
    'frequency': ['1M'],
    'decay_horizon': 21,
    'min_warmup_bars': 2,
    'stage': 'research',
    'notes': (
        'Negative sample standard deviation of the same prior-month daily dependent '
        'returns and session/fit eligibility used by the residual volatility comparison. '
        'Use the native monthly_volatility_inputs adapter.'
    ),
}


def compute(panel):
    variance = panel['prior_total_variance']
    valid = np.isfinite(variance) & variance.ge(0) & np.isfinite(panel['close']) & panel['close'].gt(0)
    return -np.sqrt(variance.where(valid))
