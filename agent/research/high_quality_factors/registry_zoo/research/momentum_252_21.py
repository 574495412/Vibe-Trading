"""External zoo adapter for the frozen research momentum proxy.

The close panel must contain adjusted closes on the independently verified
session-close calendar.  Membership and knowledge timestamps are supplied by
the caller; neither this adapter nor the registry validates their provenance.
"""

from research.high_quality_factors.membership import membership_at_close
from research.high_quality_factors.momentum import momentum_252_21


__alpha_meta__ = {
    "id": "research_momentum_252_21",
    "nickname": "PIT momentum ranking proxy, 252 minus 21 sessions",
    "theme": ["momentum"],
    "formula_latex": r"\mathrm{zscore}_x(P_{t-21}/P_{t-252}-1)",
    "columns_required": ["close"],
    "extras_required": ["pit_membership", "pit_membership_known_at"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "decay_horizon": 60,
    "min_warmup_bars": 252,
    "notes": (
        "Research-only 252/21 trading-session momentum ranking proxy. "
        "close must be adjusted and PIT membership timestamps must be genuine; "
        "the adapter cannot establish either provenance or economic quality."
    ),
}


def compute(panel):
    """Compute scores after applying the supplied as-of-close membership view."""
    close = panel["close"]
    membership = panel["pit_membership"]
    known_at = panel["pit_membership_known_at"]
    view = membership_at_close(membership, known_at)
    return momentum_252_21(close, eligible=view.eligible)
