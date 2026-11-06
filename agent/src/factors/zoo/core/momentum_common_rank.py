"""Frozen 12-1 momentum common-universe rank; local research extension."""

from src.factors.base import common_sector_rank

__alpha_meta__ = {
    "id": "core_momentum_common_rank", "theme": ["momentum"],
    "formula_latex": "rank_sector(M12)/(n_sector+1)",
    "columns_required": ["fund:earnings_quality", "fund:momentum_12_1"],
    "requires_sector": True, "universe": ["equity_us"], "frequency": ["1M"],
    "decay_horizon": 21, "min_warmup_bars": 0, "stage": "research",
    "notes": "Reproduces frozen source-bound M12 ranks on the EQ/M12 common mask. Not new factor discovery."
}


def compute(panel):
    return common_sector_rank(panel["fund:momentum_12_1"], panel["fund:earnings_quality"], panel["sector"], min_members=10)
