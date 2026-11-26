"""Apply fitted side and entry-tag probabilities."""

import numpy as np


__alpha_meta__ = {
    "id": "core_nfi_tag_payoff",
    "theme": ["momentum"],
    "formula_latex": r"\sigma(\ell_{tag})",
    "columns_required": ["close"],
    "extras_required": ["control_tag_logit"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return 1 / (1 + np.exp(-panel["control_tag_logit"]))
