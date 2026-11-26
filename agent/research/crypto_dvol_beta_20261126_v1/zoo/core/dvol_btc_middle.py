"""Weekly price opportunity score from the frozen btc beta estimate."""

__alpha_meta__ = {
    "id": "core_dvol_btc_middle",
    "theme": ["momentum"],
    "formula_latex": r"-|\beta_{\mathrm{BTC}}-\operatorname{median}\beta_{\mathrm{BTC}}|",
    "columns_required": ["close"],
    "extras_required": ["btc_beta"],
    "universe": ["crypto", "futures"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    beta = panel["btc_beta"]
    return -beta.sub(beta.median(axis=1), axis=0).abs()
