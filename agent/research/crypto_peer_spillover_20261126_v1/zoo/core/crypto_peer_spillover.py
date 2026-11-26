"""BTC-adjusted crypto peer spillover."""

from peer_scores import signals

__alpha_meta__ = {
    "id": "core_crypto_peer_spillover",
    "theme": ["momentum"],
    "formula_latex": r"\frac{1}{5}\sum_{j\in\mathrm{Peers}(i)}(r_{jt}-\hat\beta_j r_{BTC,t})",
    "columns_required": ["close"],
    "extras_required": ["members"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 62,
    "stage": "research",
}


def compute(panel):
    return signals(panel)[1]
