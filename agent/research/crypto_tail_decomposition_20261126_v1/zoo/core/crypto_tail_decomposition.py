"""Expected signed frequency of large forward moves."""

__alpha_meta__ = {
    "id": "core_crypto_tail_decomposition",
    "theme": ["momentum", "volatility"],
    "formula_latex": r"P(|r|\ge 0.05)\left(2P(r>0\mid |r|\ge 0.05)-1\right)",
    "columns_required": ["close"],
    "extras_required": ["large_prob", "conditional_up"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 180,
    "stage": "research",
}


def compute(panel):
    return panel["large_prob"] * (2 * panel["conditional_up"] - 1)
