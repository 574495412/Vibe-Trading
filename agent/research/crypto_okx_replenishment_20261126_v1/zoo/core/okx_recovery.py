"""OKX replenishment study recovery score from causal inputs."""

__alpha_meta__ = {
    "id": "core_okx_recovery",
    "theme": ["microstructure"],
    "formula_latex": r"p_{bid}-p_{ask}",
    "columns_required": ["close"],
    "extras_required": ["recovery"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["recovery"]
