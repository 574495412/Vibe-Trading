"""One-day raw return reversal on native daily inputs."""

import numpy as np


__alpha_meta__ = {
    "id": "core_crypto_day_reversal_control",
    "theme": ["reversal"],
    "formula_latex": r"-\log(C_t/C_{t-1})",
    "columns_required": ["close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 2,
    "stage": "research",
}


def compute(panel):
    close = panel["close"]
    return -np.log(close / close.shift(1))
