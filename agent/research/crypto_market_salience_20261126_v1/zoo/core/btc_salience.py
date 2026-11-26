"""Negative salience using the contemporary BTC return control."""

from crypto_market_salience_20261126_v1.salience import negative_salience


__alpha_meta__ = {
    "id": "core_crypto_btc_salience_7",
    "theme": ["sentiment", "reversal"],
    "formula_latex": r"\overline{r_i}-E_{\text{salience},r_{BTC}}(r_i)",
    "columns_required": ["close"],
    "extras_required": ["btc_return"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 8,
    "stage": "research",
}


def compute(panel):
    return negative_salience(panel["close"], panel["btc_return"])
