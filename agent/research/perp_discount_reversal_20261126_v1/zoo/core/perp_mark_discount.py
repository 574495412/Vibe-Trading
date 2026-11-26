"""Mark-price discount as a standalone control."""

from discount_signal import discount

__alpha_meta__ = {
    "id": "core_perp_mark_discount",
    "theme": ["microstructure"],
    "formula_latex": r"[\log(M_t/P_t)]_+/\max(10^{-4}, med_{42,t-1}|\log(M/P)|)",
    "columns_required": ["close"],
    "extras_required": ["mark_close", "traded_close"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 6,
    "min_warmup_bars": 43,
    "stage": "research",
}


def compute(panel):
    return discount(panel)
