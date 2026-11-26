"""BTC-adjusted own-coin momentum control on common peer support."""

from peer_scores import signals

__alpha_meta__ = {
    "id": "core_crypto_residual_own",
    "theme": ["momentum"],
    "formula_latex": r"r_{it}-\hat\beta_i r_{BTC,t}",
    "columns_required": ["close"],
    "extras_required": ["members"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 62,
    "stage": "research",
}


def compute(panel):
    return signals(panel)[0]
