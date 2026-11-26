"""Negative downside semideviation from 63 completed equity sessions."""
import numpy as np

__alpha_meta__ = {
    "id": "core_equity_low_downside_rms_63",
    "nickname": "63 日低下行半偏差",
    "theme": ["volatility"],
    "formula_latex": r"-\sqrt{\frac{1}{63}\sum_{j=0}^{62}\min(r_{t-j},0)^2}",
    "columns_required": ["close"],
    "extras_required": ["session_return"],
    "universe": ["equity_us", "equity_hk"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 64,
    "stage": "research",
    "notes": (
        "Use the native session_returns adapter with admitted daily return units and "
        "a complete exchange-session grid. Positive returns contribute zero. Missing "
        "or unsupported returns invalidate the entire 63-session window. Higher score "
        "means lower downside semideviation, without changing account exposure."
    ),
}


def compute(panel):
    returns = panel["session_return"].where(np.isfinite(panel["session_return"]))
    downside_variance = returns.clip(upper=0).pow(2).rolling(63, min_periods=63).mean()
    return -np.sqrt(downside_variance)
