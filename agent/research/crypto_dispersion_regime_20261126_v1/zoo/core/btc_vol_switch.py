"""Switch the same signal on the BTC seven-day volatility regime."""

__alpha_meta__ = {
    "id": "core_crypto_dispersion_btc_control",
    "theme": ["momentum", "reversal"],
    "formula_latex": r"r_{7d}(1-2 I_{\mathrm{high\ BTC\ volatility}})",
    "columns_required": ["close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
    "extras_required": ["seven_day_return","high_btc_volatility"],
}


def compute(panel):
    return panel["seven_day_return"] * (1 - 2 * panel["high_btc_volatility"])
