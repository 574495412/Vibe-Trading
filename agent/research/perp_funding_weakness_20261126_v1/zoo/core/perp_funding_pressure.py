"""Recent settled funding surprise as the standalone short control."""

from short_scores import funding_pressure

__alpha_meta__ = {
    "id": "core_perp_funding_pressure",
    "theme": ["microstructure"],
    "formula_latex": r"[f_t-\bar f_{t-7:t-1}]_+ 1(f_t>0)",
    "columns_required": ["close"],
    "extras_required": ["observed_funding_day"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 8,
    "stage": "research",
}


def compute(panel):
    return funding_pressure(panel)
