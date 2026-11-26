"""Research-only causal adaptation, not source portfolio replication."""
from src.quantlib.monthly_volume_trend import negative_monthly_volume_trend as compute

__alpha_meta__ = {
    "id": "core_neg_monthly_volume_trend",
    "nickname": "Negative long-run monthly share-volume trend",
    "theme": ["volume", "liquidity"],
    "formula_latex": r"-\widehat\beta_{V,t,60}/\overline V_{t,60}",
    "columns_required": ["volume"],
    "extras_required": ["selection_eligible"],
    "universe": ["equity_us"], "frequency": ["1M"],
    "min_warmup_bars": 0, "decay_horizon": 252, "stage": "research",
    "notes": "Input volume is complete-calendar monthly nominal share sums, not daily rows or turnover. OLS with intercept over60 calendar months requires30 finite months; gaps never compress. Source metadata negative sign retained. Causal1/99percentile trimming within current eligible cross-section explicitly differs from pinned source global full-sample trim. Caller owns monthly units/as-of eligibility. This definition is not CRSP, source12month long-short portfolio or an accepted independent alpha. No source GPL code/utilities imported or executed.",
}
