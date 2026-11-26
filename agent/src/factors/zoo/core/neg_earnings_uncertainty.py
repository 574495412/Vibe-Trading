"""Low lexical uncertainty in a source-validated earnings narrative excerpt."""
import numpy as np

__alpha_meta__ = {
    'id': 'core_neg_earnings_uncertainty',
    'theme': ['sentiment'],
    'formula_latex': r'-N_{uncertainty}/N_{alphabetic}',
    'columns_required': ['close'],
    'extras_required': ['earnings_uncertainty_fraction'],
    'universe': ['equity_us'],
    'frequency': ['1M'],
    'min_warmup_bars': 0,
    'decay_horizon': 21,
    'stage': 'research',
    'notes': 'Local directional hypothesis, not a source-proven return premium or full10K replication. '
             'Native earnings_uncertainty validates pinned pre-window LM2014, exact original '
             'selected 8K2.02 issuer/excerpt and clocks. First64 eligible sentences before disclaimer '
             'boundary, ASCII tokens, occurrence fraction, no stemming/negation/LLM. Missing source '
             'stays unknown. Same events as existing filing reaction; not an independent news corpus. '
             'Local individual research only; dictionary commercial rights not established.',
}


def compute(panel):
    values = panel['earnings_uncertainty_fraction'].astype(float)
    return -values.where(np.isfinite(values) & values.ge(0) & values.le(1))
