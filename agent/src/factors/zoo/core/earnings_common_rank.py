"""Frozen earnings-quality common-universe rank; local research extension."""

from src.factors.base import common_sector_rank

__alpha_meta__ = {
    "id": "core_earnings_common_rank", "theme": ["quality"],
    "formula_latex": "rank_sector(EQ)/(n_sector+1)",
    "columns_required": ["fund:earnings_quality", "fund:momentum_12_1"],
    "requires_sector": True, "universe": ["equity_us"], "frequency": ["1M"],
    "decay_horizon": 21, "min_warmup_bars": 0, "stage": "research",
    "notes": "Frozen PIT EQ=(same-filing current quarter NI-prior-year quarter NI)/assets. "
    "Consumes source-bound EQ/M12 raw scores; both must be present; sector minimum 10. "
    "This module reproduces the frozen ranking, not SEC extraction or a new validated alpha."
}


def compute(panel):
    return common_sector_rank(panel["fund:earnings_quality"], panel["fund:momentum_12_1"], panel["sector"], min_members=10)
