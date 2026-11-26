"""Score NFI entries with the frozen price model."""

from scipy.special import expit


__alpha_meta__ = {
    "id": "core_nfi_flow_price",
    "theme": ["momentum"],
    "formula_latex": r"\operatorname{logistic}(\ell_{\mathrm{price}})",
    "columns_required": ["close"],
    "extras_required": ["price_logit"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return expit(panel["price_logit"])
