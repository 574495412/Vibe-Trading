"""Price reversal control with trailing volatility normalization."""

from discount_signal import selloff

__alpha_meta__ = {
    "id": "core_perp_selloff_control",
    "theme": ["reversal"],
    "formula_latex": r"[-\log(C_t/O_t)/\sigma_{42,t-1}]_+",
    "columns_required": ["open", "close"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 6,
    "min_warmup_bars": 43,
    "stage": "research",
}


def compute(panel):
    return selloff(panel)
