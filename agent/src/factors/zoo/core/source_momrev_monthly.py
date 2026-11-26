"""Research-only source momentum/old-return quintile intersection."""
from src.quantlib.momentum_reversal import source_momrev as compute

__alpha_meta__ = {
    "id": "core_source_momrev_monthly", "nickname": "Source momentum and long-term reversal intersection",
    "theme": ["momentum", "reversal"],
    "formula_latex": r"1[Q_5(M_{t-5:t-1})=5,Q_5(M_{t-36:t-13})=1];\;0[Q_5(M_{t-5:t-1})=1,Q_5(M_{t-36:t-13})=5]",
    "columns_required": ["close"],
    "extras_required": ["momrev_short_momentum", "momrev_old_momentum", "selection_eligible"],
    "universe": ["equity_us"], "frequency": ["1M"], "min_warmup_bars": 0,
    "decay_horizon": 63, "stage": "research",
    "notes": "Independent mathematical adaptation of pinned OpenSourceAP MomRev (Chan/Ko2006). "
    "Five lagged monthly returns and 24 monthly returns at lags13-36, source qcut/drop-duplicate bins; "
    "only opposite extreme intersections are finite, all other cells remain unselected/NaN. "
    "Native input owner requires complete calendar months, no missing-return zero fill, and disclosed event/universe guards. "
    "Price-only source adaptation is not CRSP total-return replication; monthly Top10/drop1 is not source3month long-short cohorts. "
    "No source GPL implementation/utilities imported or executed; no predictive or economic promotion."
}
