"""Standardized post-breakout displacement from the rolling vwap reference."""

import numpy as np

__alpha_meta__ = {
    "id": "core_crypto_avwap_rolling",
    "theme": ["volume", "momentum"],
    "formula_latex": r"\log(P/P_{\mathrm{ref}})/\sigma_{24}",
    "columns_required": ["close"],
    "extras_required": ["rolling_vwap", "lagged_risk"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 3,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return np.log(panel["close"].div(panel["rolling_vwap"])).div(panel["lagged_risk"])
