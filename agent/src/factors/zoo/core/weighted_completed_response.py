"""Weighted mean of admitted completed event-window price responses."""
import numpy as np

__alpha_meta__={
    'id':'core_weighted_completed_response','nickname':'Weighted completed event response history',
    'theme':['momentum'],'formula_latex':r'\frac{\sum_{e\in H_t}w_e r_{i,e}}{\sum_{e\in H_t}w_e}',
    'columns_required':['close'],'extras_required':['event_weighted_response_sum','event_weight_sum','event_complete_windows'],
    'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,'decay_horizon':21,'stage':'research',
    'notes':'Generic local mathematical aggregation,not a new published alpha or sentiment classifier. '
            'Native completed_response_moments owns availability/completion/365day admission. '
            'Require at least2observed stockwindows and positive totalweight. FOMC text weights '
            'use released-prefix log(N/df)cosine novelty. Weights1provide exact-window control. '
            'No future label,portfolio allocation or account return enters this factor.'}


def compute(panel):
    numerator,denominator,n=panel['event_weighted_response_sum'],panel['event_weight_sum'],panel['event_complete_windows']
    valid=np.isfinite(numerator)&np.isfinite(denominator)&denominator.gt(0)&np.isfinite(n)&n.ge(2)&n.eq(np.floor(n))
    return (numerator/denominator.where(denominator.gt(0))).where(valid)
