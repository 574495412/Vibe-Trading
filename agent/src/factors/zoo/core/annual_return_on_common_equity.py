"""Pinned OpenSourceAP RoE ratio with explicit local annual SEC inputs."""
import numpy as np
import pandas as pd

__alpha_meta__ = {
    'id': 'core_annual_return_on_common_equity',
    'theme': ['quality'],
    'formula_latex': r'NI/CEQ',
    'columns_required': ['fund:annual_parent_net_income', 'fund:conditional_common_equity'],
    'universe': ['equity_us'],
    'frequency': ['1d'],
    'decay_horizon': 252,
    'min_warmup_bars': 0,
    'stage': 'research',
    'notes': 'Positive source direction; finite signed NI and nonzero signed CEQ. '
             'Same selected annual SEC parent NetIncomeLoss/common equity identity, '
             'not Compustat NI/CEQ or original paper replication. Negative equity '
             'is retained by source; negative/negative ratios are not economic quality certification. '
             'Source abs(prc)>5 filter belongs to the native input/analysis cohort. '
             'June12month source metadata differs from monthly local labels/holdings.',
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    income = panel['fund:annual_parent_net_income']
    equity = panel['fund:conditional_common_equity']
    valid = np.isfinite(income) & np.isfinite(equity) & equity.ne(0)
    with np.errstate(divide='ignore', invalid='ignore', over='ignore'):
        result = income.where(valid) / equity.where(valid)
    return result.where(np.isfinite(result))
