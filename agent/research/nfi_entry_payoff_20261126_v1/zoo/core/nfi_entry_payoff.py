"""Apply the frozen tag and market log-odds components."""

import numpy as np


__alpha_meta__ = {
    "id": "core_nfi_entry_payoff",
    "theme": ["momentum", "volatility"],
    "formula_latex": r"\sigma(\ell_{tag}+\ell_{market})",
    "columns_required": ["close"],
    "extras_required": ["candidate_tag_logit", "market_logit"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return 1 / (1 + np.exp(-panel["candidate_tag_logit"] - panel["market_logit"]))
