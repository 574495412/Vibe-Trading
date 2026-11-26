"""Corwin–Schultz spread on consecutive UTC candles in a 24/7 market."""

import numpy as np


__alpha_meta__ = {
    "id": "core_crypto_highlow_spread_28d",
    "theme": ["liquidity"],
    "formula_latex": r"\mathrm{mean}_{28}(2\tanh(\max(\alpha,0)/2))",
    "columns_required": ["high", "low"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 29,
    "stage": "research",
}


def compute(panel):
    high, low = panel["high"], panel["low"]
    previous_high, previous_low = high.shift(), low.shift()
    complete = high.notna() & low.notna() & previous_high.notna() & previous_low.notna()
    daily_range = np.log(high / low)
    beta = daily_range.pow(2) + daily_range.shift().pow(2)
    highest = high.where(high.ge(previous_high), previous_high)
    lowest = low.where(low.le(previous_low), previous_low)
    gamma = np.log(highest / lowest).pow(2)
    denominator = 3 - 2 * np.sqrt(2)
    alpha = (np.sqrt(2 * beta) - np.sqrt(beta)) / denominator - np.sqrt(gamma / denominator)
    spread = 2 * np.tanh(alpha.clip(lower=0) / 2)
    return spread.where(complete).rolling(28).mean()
