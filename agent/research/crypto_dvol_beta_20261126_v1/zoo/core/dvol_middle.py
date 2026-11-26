"""Weekly price opportunity score from the frozen dvol beta estimate."""

__alpha_meta__ = {
    "id": "core_dvol_middle",
    "theme": ["volatility"],
    "formula_latex": r"-|\beta_{\mathrm{DVOL}}-\operatorname{median}\beta_{\mathrm{DVOL}}|",
    "columns_required": ["close"],
    "extras_required": ["dvol_beta"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    beta = panel["dvol_beta"]
    return -beta.sub(beta.median(axis=1), axis=0).abs()
