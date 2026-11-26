"""Local session-based adaptation of the crypto relative-strength stake input."""

import numpy as np

__alpha_meta__ = {
    "id": "core_benchmark_relative_strength_30",
    "nickname": "相对基准30交易日强度",
    "theme": ["momentum"],
    "formula_latex": r"(P_t/P_{t-30})/(B_t/B_{t-30})-1",
    "columns_required": ["close"],
    "extras_required": ["benchmark_close"],
    "universe": ["equity_us", "equity_hk", "crypto"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 31,
    "stage": "research",
    "notes": (
        "Local 30-session total-return adaptation of the Freqtrade research "
        "StrengthAllocation 30-calendar-day stake input. Not an upstream NFI "
        "factor or validated alpha. A common benchmark preserves the same "
        "cross-sectional ordering as ordinary 30-session momentum; this is "
        "not an independent new stock-selection discovery. Missing interior "
        "observations censor the whole lookback; no forward filling."
    ),
}


def compute(panel):
    asset = panel["close"].where(lambda f: np.isfinite(f) & f.gt(0))
    benchmark = panel["benchmark_close"].where(lambda f: np.isfinite(f) & f.gt(0))
    complete = (asset.notna() & benchmark.notna()).rolling(31, min_periods=31).sum().eq(31)
    return asset.div(asset.shift(30)).div(benchmark.div(benchmark.shift(30))).sub(1).where(complete)
