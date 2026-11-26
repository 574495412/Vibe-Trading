"""Independently implemented pinned TuringTrader v1 characteristic."""
import numpy as np

__alpha_meta__ = {'id': 'core_source_ema_rsi2_reversion',
 'nickname': 'Source EMA RSI2 reversal',
 'theme': ['reversal'],
 'formula_latex': '100-RSI^{EMA(2/3)}_{2,t}',
 'columns_required': ['close'],
 'extras_required': ['source_rsi2'],
 'universe': ['equity_us'],
 'frequency': ['1d'],
 'min_warmup_bars': 0,
 'decay_horizon': 5,
 'stage': 'research',
 'notes': 'Local source adaptation,not Wilder RSI or book reproduction. Native connors_inputs owns '
          'price-difference EMAalpha2/3,zero segment seeds,split-unit history and200bar '
          'contiguous/event admission. Registry computes no future return or portfolio.'}


def compute(panel):
    rsi = panel['source_rsi2']
    return (100-rsi).where(np.isfinite(rsi) & rsi.ge(0) & rsi.le(100))
