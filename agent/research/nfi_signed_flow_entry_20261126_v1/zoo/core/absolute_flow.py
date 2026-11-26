"""Score NFI entries with the frozen absolute flow model."""

from scipy.special import expit


__alpha_meta__ = {
    "id": "core_nfi_flow_absolute_flow",
    "theme": ["momentum"],
    "formula_latex": r"\operatorname{logistic}(\ell_{\mathrm{absolute flow}})",
    "columns_required": ["close"],
    "extras_required": ["absolute_flow_logit"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return expit(panel["absolute_flow_logit"])
