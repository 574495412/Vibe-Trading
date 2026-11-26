"""Rank nominal stablecoin supply growth less contemporaneous token momentum."""

__alpha_meta__ = {
    "id": "core_crypto_supply_price_gap",
    "theme": ["growth", "reversal"],
    "formula_latex": r"\operatorname{pctRank}(\Delta_7\log S)-\operatorname{pctRank}(\Delta_7\log C)",
    "columns_required": ["close"],
    "extras_required": ["growth", "past_return"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 10,
    "stage": "research",
}


def compute(panel):
    return panel["growth"].rank(axis=1, pct=True) - panel["past_return"].rank(axis=1, pct=True)
