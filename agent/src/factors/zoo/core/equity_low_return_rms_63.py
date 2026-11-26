"""Negative zero-centered return RMS, matched to downside semideviation."""
import numpy as np

__alpha_meta__ = {
    "id": "core_equity_low_return_rms_63",
    "nickname": "63 日低收益均方根",
    "theme": ["volatility"],
    "formula_latex": r"-\sqrt{\frac{1}{63}\sum_{j=0}^{62}r_{t-j}^2}",
    "columns_required": ["close"],
    "extras_required": ["session_return"],
    "universe": ["equity_us", "equity_hk"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 64,
    "stage": "research",
    "notes": (
        "Same session returns, denominator, and complete windows as downside "
        "semideviation. Includes both signs. This is a zero-centered second moment."
    ),
}


def compute(panel):
    returns = panel["session_return"].where(np.isfinite(panel["session_return"]))
    second_moment = returns.pow(2).rolling(63, min_periods=63).mean()
    return -np.sqrt(second_moment)
