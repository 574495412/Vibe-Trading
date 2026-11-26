"""Two consecutive source EMA-RSI2 observations; no label dependency."""
import numpy as np

__alpha_meta__ = {'id': 'core_source_cum_ema_rsi2_reversion',
 'nickname': 'Source cumulative EMA RSI2 reversal',
 'theme': ['reversal'],
 'formula_latex': '200-RSI^{EMA(2/3)}_{2,t}-RSI^{EMA(2/3)}_{2,t-1}',
 'columns_required': ['close'],
 'extras_required': ['source_rsi2', 'source_previous_rsi2'],
 'universe': ['equity_us'],
 'frequency': ['1d'],
 'min_warmup_bars': 0,
 'decay_horizon': 5,
 'stage': 'research',
 'notes': 'Local independently implemented pinned source arithmetic. Explicit prior '
          'same-XNYS-session input;missing previous observation remains unknown. Underlying RSI '
          'uses EMA2/3,not Wilder. No third-party code copied/imported/executed.'}


def compute(panel):
    now, prior = panel['source_rsi2'], panel['source_previous_rsi2']
    valid = np.isfinite(now) & now.ge(0) & now.le(100) & np.isfinite(prior) & prior.ge(0) & prior.le(100)
    return (200-now-prior).where(valid)
