"""Score NFI entries with the frozen normalized flow model."""

from scipy.special import expit


__alpha_meta__ = {
    "id": "core_nfi_flow_normalized_flow",
    "theme": ["momentum"],
    "formula_latex": r"\operatorname{logistic}(\ell_{\mathrm{normalized flow}})",
    "columns_required": ["close"],
    "extras_required": ["normalized_flow_logit"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return expit(panel["normalized_flow_logit"])
