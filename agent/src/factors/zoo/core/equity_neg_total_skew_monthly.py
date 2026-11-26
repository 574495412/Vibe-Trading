"""Low previous-month total skewness on the same complete return windows."""
import numpy as np

__alpha_meta__ = {
    "id": "core_equity_neg_total_skew_monthly",
    "nickname": "上月低总收益偏度",
    "theme": ["volatility"],
    "formula_latex": r"-E[(r-E[r])^3]/E[(r-E[r])^2]^{3/2}",
    "columns_required": ["close"],
    "extras_required": ["prior_total_skewness"],
    "universe": ["equity_us", "equity_hk"],
    "frequency": ["1M"],
    "decay_horizon": 21,
    "min_warmup_bars": 2,
    "stage": "research",
    "notes": "Matched total-skewness control for the local residual-skewness factor. "
        "Native adapter uses the previous complete month, at least 15 sessions, all observations, "
        "population central moments and an intercept-bearing estimable residual model. "
        "US returns are stock return minus daily RF, not exactly the source's raw ReturnSkew. "
        "HK uses HKD action-aware return proxies. Degenerate moments remain unknown. "
        "An extra month lag and current data vintage limit original-study comparison.",
}


def compute(panel):
    value = panel["prior_total_skewness"]
    return -value.where(np.isfinite(value) & np.isfinite(panel["close"]) & panel["close"].gt(0))
