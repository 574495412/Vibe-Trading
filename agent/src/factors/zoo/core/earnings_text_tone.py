"""Positive frozen FinBERT tone of the already selected original earnings exhibit."""
import numpy as np

__alpha_meta__ = {
    'id': 'core_earnings_text_tone',
    'theme': ['sentiment'],
    'formula_latex': r'\operatorname{mean}_{s\in D}[P_s(positive)-P_s(negative)]',
    'columns_required': ['close'],
    'extras_required': ['earnings_text_tone'],
    'universe': ['equity_us'],
    'frequency': ['1M'],
    'min_warmup_bars': 0,
    'decay_horizon': 90,
    'stage': 'research',
    'notes': 'Local text-input extension, not upstream official alpha or stock-return classifier. '
             'Native earnings_text_panel validates original selected issuer/accession, clocks, pinned '
             'pre-window model and sentence probability arithmetic; unknown text stays missing. '
             'Issuer exhibit tone is not full media news or macro consensus. Model weights permit '
             'local noncommercial research only; no promotion or economic validation implied.',
}


def compute(panel):
    value = panel['earnings_text_tone'].astype(float)
    return value.where(np.isfinite(value) & value.ge(-1) & value.le(1))
