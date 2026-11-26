"""Complete-input local adaptation of pinned OpenSourceAP MRreversal."""
import numpy as np

__alpha_meta__ = {
    'id': 'core_medium_run_reversal_18_13',
    'theme': ['reversal'],
    'formula_latex': r'-\left[\prod_{k=13}^{18}(1+R_{t-k})-1\right]',
    'columns_required': ['close'],
    'extras_required': ['reversal_month_lag13', 'reversal_month_lag14', 'reversal_month_lag15',
                        'reversal_month_lag16', 'reversal_month_lag17', 'reversal_month_lag18',
                        'selection_eligible'],
    'universe': ['equity_us'],
    'frequency': ['1M'],
    'min_warmup_bars': 0,
    'decay_horizon': 252,
    'stage': 'research',
    'notes': 'Pinned OpenSourceAP MRreversal negative direction, six exact calendar lags13..18. '
             'Complete positive-price returns only; source observed-missing-as-zero is not applied. '
             'Native input reuses the existing37prior-month nonordinary identity guard and original eligibility. '
             'Price-only fixed2022US495/monthly diagnostics and holdings differ from source CRSP/June12month portfolio. '
             'Source metadata is2_likely/3_distant, not a strong paper replication. '
             'Related to existing momentum/reversal mechanisms; no independent-alpha or return approval.',
}


def compute(panel):
    close = panel['close']
    eligible = panel['selection_eligible']
    if eligible.isna().any().any() or not all(dtype == bool for dtype in eligible.dtypes):
        raise ValueError('Boolean source selection eligibility required')
    product = close * 0 + 1
    valid = eligible & np.isfinite(close) & close.gt(0)
    for lag in (13, 14, 15, 16, 17, 18):
        value = panel[f'reversal_month_lag{lag}']
        valid &= np.isfinite(value) & value.gt(-1)
        with np.errstate(over='ignore', invalid='ignore'):
            product *= 1 + value
    result = 1 - product
    return result.where(valid & np.isfinite(result))
