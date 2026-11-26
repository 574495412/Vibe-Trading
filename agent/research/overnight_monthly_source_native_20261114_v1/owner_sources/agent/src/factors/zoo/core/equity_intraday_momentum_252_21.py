"""Local 12-minus-1 session adaptation of an open-to-close momentum signal.

Concept: Barardehi, Bogousslavsky and Muravyev, day/night signal research.
This is a daily input characteristic, not a strategy that harvests only daytime
returns, nor a reproduction of the paper's calendar-month/long-short experiment.
"""
import numpy as np

__alpha_meta__ = {
    'id': 'core_equity_intraday_momentum_252_21',
    'nickname': '日内分量12-1动量',
    'theme': ['momentum'],
    'formula_latex': r'\prod_{s=t-251}^{t-21}(C_s/O_s)-1',
    'columns_required': ['open', 'close'],
    'universe': ['equity_us', 'equity_hk'],
    'frequency': ['1D', '1M'],
    'min_warmup_bars': 252,
    'decay_horizon': 21,
    'stage': 'research',
    'notes': 'Local positive 231-session compounded open-to-close signal, skipping21 recent sessions. '
             'Each daily open and close must use the same share/price units; never mix nominal open with total-return close. '
             'Missing/nonpositive/nonfinite quotes invalidate the full window, never a zero daily return. '
             'Same-day unit multipliers cancel; historical feed/auction validity remains caller-owned. '
             'Do not interpret signal decomposition as an executable intraday-only account.',
}


def compute(panel):
    opened = panel['open'].where(lambda x: np.isfinite(x) & x.gt(0))
    closed = panel['close'].where(lambda x: np.isfinite(x) & x.gt(0))
    daily_log = np.log(closed) - np.log(opened)
    with np.errstate(over='ignore', invalid='ignore'):
        result = np.expm1(daily_log.rolling(231, min_periods=231).sum().shift(21))
    return result.replace([np.inf, -np.inf], np.nan)
