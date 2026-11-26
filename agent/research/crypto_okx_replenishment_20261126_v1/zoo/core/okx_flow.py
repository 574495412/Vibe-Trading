"""OKX replenishment study flow score from causal inputs."""

__alpha_meta__ = {
    "id": "core_okx_flow",
    "theme": ["microstructure"],
    "formula_latex": r"(V_{buy}-V_{sell})/(V_{buy}+V_{sell})",
    "columns_required": ["close"],
    "extras_required": ["flow"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["flow"]
