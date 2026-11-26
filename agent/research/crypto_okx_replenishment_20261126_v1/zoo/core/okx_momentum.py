"""OKX replenishment study momentum score from causal inputs."""

__alpha_meta__ = {
    "id": "core_okx_momentum",
    "theme": ["momentum"],
    "formula_latex": r"r_{5m}",
    "columns_required": ["close"],
    "extras_required": ["momentum"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["momentum"]
