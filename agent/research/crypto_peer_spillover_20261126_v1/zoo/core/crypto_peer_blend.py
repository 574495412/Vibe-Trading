"""Equal-rank blend of peer spillover and own residual momentum."""

from peer_scores import signals

__alpha_meta__ = {
    "id": "core_crypto_peer_blend",
    "theme": ["momentum"],
    "formula_latex": r"(\mathrm{rank}(\mathrm{Peer}_i)+\mathrm{rank}(\mathrm{Own}_i))/2-1/2",
    "columns_required": ["close"],
    "extras_required": ["members"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 62,
    "stage": "research",
}


def compute(panel):
    own, peer = signals(panel)
    return (own.rank(axis=1, pct=True) + peer.rank(axis=1, pct=True)) / 2 - .5
