"""Relative equity share volume of the last session in a 50-session window."""
import numpy as np

__alpha_meta__ = {
    'id': 'core_equity_relative_volume_50',
    'nickname': '50 日相对成交量分位',
    'theme': ['volume'],
    'formula_latex': r'\operatorname{Rank}_{s=t-49,\ldots,t}(V_{i,t})/50',
    'columns_required': ['volume'],
    'universe': ['equity_us','equity_hk'],
    'frequency': ['1d'],
    'decay_horizon': 20,
    'min_warmup_bars': 50,
    'stage': 'research',
    'notes': (
        'Average-tie within-security share volume percentile including the completed '
        'current session. Supply a complete local session grid and mask nonordinary '
        'actions before calculation. Fifty finite positive observations are required. '
        'This is a continuous characteristic inspired by the daily extreme-volume '
        'test in Gervais, Kaniel and Mingelgrin, with local month-end selection.'
    ),
}


def compute(panel):
    volume=panel['volume'].astype(float)
    clean=volume.where(np.isfinite(volume) & volume.gt(0))
    return clean.rolling(50,min_periods=50).rank(method='average',pct=True)
