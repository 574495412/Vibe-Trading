"""Local low-friction hypothesis using the source AR2 spread measurement."""
import numpy as np

__alpha_meta__ = {
    'id': 'core_equity_neg_ar2_spread_month',
    'nickname': 'Negative calendar-month AR2 estimated spread',
    'theme': ['liquidity', 'microstructure'],
    'formula_latex': r'-\operatorname{Mean}_{u\in m}\sqrt{\max(4(c_{u-1}-\eta_{u-1})(c_{u-1}-\eta_u),0)}',
    'columns_required': ['close'],
    'extras_required': ['ar2_highlowclose_spread_month'],
    'universe': ['equity_us'], 'frequency': ['1M'],
    'min_warmup_bars': 0, 'decay_horizon': 21, 'stage': 'research',
    'notes': 'Independent source formula from eguidotti/bidask@1caba55d63ebab6c855536be51c43bdfc48d2dec '
             'r/R/ar.R AR2,MIT,R2.1.5;Abdi-Ranaldo2017 spread measurement. '
             'Negative direction is a local return hypothesis,not an author trading premium. '
             'Native ar2_spread owns logged HLC,two-day right-end clocks,clamp-before-sqrt/mean. '
             'Strict public-data adaptation:12complete pairs,full XNYS month,known-event-month exclusion;'
             'bad/stale days remain unknown instead of source carry. '
             'Estimated log spread is not an observed quote,cost override,capacity or account return.'
}


def compute(panel):
    spread = panel['ar2_highlowclose_spread_month']
    close = panel['close']
    valid = np.isfinite(spread) & spread.ge(0) & np.isfinite(close) & close.gt(0)
    return (-spread).where(valid)
