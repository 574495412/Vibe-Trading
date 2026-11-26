"""Rank the joint severity and early recovery following a broad decline."""

__alpha_meta__ = {
    "id": "core_crypto_panic_rebound",
    "theme": ["reversal", "momentum"],
    "formula_latex": r"\operatorname{pctRank}(L)\operatorname{pctRank}(B/L)",
    "columns_required": ["close"],
    "extras_required": ["loss", "recovery"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return panel["loss"].rank(axis=1, pct=True) * panel["recovery"].rank(axis=1, pct=True)
