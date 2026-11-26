"""Low previous-month idiosyncratic skewness, a local ReturnSkew3F adaptation."""
import numpy as np

__alpha_meta__ = {
    "id": "core_equity_neg_resid_skew_monthly",
    "nickname": "上月低残差偏度",
    "theme": ["volatility"],
    "formula_latex": r"-E[(e-E[e])^3]/E[(e-E[e])^2]^{3/2}",
    "columns_required": ["close"],
    "extras_required": ["prior_residual_skewness"],
    "universe": ["equity_us", "equity_hk"],
    "frequency": ["1M"],
    "decay_horizon": 21,
    "min_warmup_bars": 2,
    "stage": "research",
    "notes": "Use monthly_volatility_inputs.lagged_monthly_moments(include_skewness=True). "
        "Previous complete calendar month only, at least 15 sessions and no missing returns. "
        "US residuals use excess returns and FF3 with intercept; HK uses a local ETF with intercept. "
        "Population skewness matches the pinned OpenSourceAP Polars default, not unbiased sample skewness. "
        "Negative sign follows SignalDoc ReturnSkew3F=-1. An extra month lag, stricter full-session "
        "coverage and HK single-market model differ from the original CRSP implementation. "
        "Current data vintage is not historical dissemination certification.",
}


def compute(panel):
    value = panel["prior_residual_skewness"]
    return -value.where(np.isfinite(value) & np.isfinite(panel["close"]) & panel["close"].gt(0))
