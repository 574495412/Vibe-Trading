"""Successive original earnings-category exhibit tone change, not quarter proof."""
import numpy as np

__alpha_meta__ = {
    "id": "core_earnings_tone_change",
    "theme": ["sentiment"],
    "formula_latex": r"T_{i,k}-T_{i,k-1},\quad T=\operatorname{mean}(P_+-P_-)",
    "columns_required": ["close"],
    "extras_required": ["current_earnings_tone", "previous_earnings_tone"],
    "universe": ["equity_us"],
    "frequency": ["1M"],
    "min_warmup_bars": 0,
    "decay_horizon": 90,
    "stage": "research",
    "notes": "Demers-Vega2008 optimistic-language innovation motivates a local FinBERT adaptation. "
             "Native SEC sequence and tone admissions must supply distinct immediate original2.02 "
             "events, exact issuer/clocks, prior selection and complete fixed source corpus. "
             "These are not certified consecutive fiscal quarters, dictionary scores, market "
             "consensus surprises or source-paper portfolio replication. No fullsample scaling. "
             "Unknown pairs remain missing; classifier probabilities are not expected returns. "
             "Research only; original FinBERT noncommercial model license applies.",
}


def compute(panel):
    current = panel["current_earnings_tone"].astype(float)
    previous = panel["previous_earnings_tone"].astype(float)
    valid = (np.isfinite(current) & np.isfinite(previous)
             & current.ge(-1) & current.le(1) & previous.ge(-1) & previous.le(1))
    return (current - previous).where(valid)
