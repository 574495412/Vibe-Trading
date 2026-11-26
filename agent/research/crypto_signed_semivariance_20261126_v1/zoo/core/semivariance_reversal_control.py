"""One-day price reversal on the semivariance input clock."""

__alpha_meta__ = {
    "id": "core_semivariance_reversal_control",
    "theme": ["reversal"],
    "formula_latex": r"-\log(C_t/C_{t-1})",
    "columns_required": ["close"],
    "extras_required": ["prior_close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}

import numpy as np


def compute(panel):
    return -np.log(panel["close"].div(panel["prior_close"]))
