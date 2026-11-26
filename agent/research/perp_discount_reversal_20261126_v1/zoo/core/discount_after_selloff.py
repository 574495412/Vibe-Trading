"""Rank selloffs by the simultaneous traded-price dislocation."""

from discount_signal import discount, selloff

__alpha_meta__ = {
    "id": "core_discount_after_selloff",
    "theme": ["reversal", "microstructure"],
    "formula_latex": r"[-r_t/\sigma_{42,t-1}]_+ [\log(M_t/P_t)]_+/\max(10^{-4}, med_{42,t-1}|\log(M/P)|)",
    "columns_required": ["open", "close"],
    "extras_required": ["mark_close", "traded_close"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 6,
    "min_warmup_bars": 43,
    "stage": "research",
    "notes": "Local hypothesis using the synchronized Binance close prices and a strictly lagged scale.",
}


def compute(panel):
    return selloff(panel) * discount(panel)
