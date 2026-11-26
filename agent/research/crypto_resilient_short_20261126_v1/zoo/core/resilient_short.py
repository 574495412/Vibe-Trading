"""Short the strongest relative performers that are still down."""

__alpha_meta__ = {
    "id": "core_crypto_resilient_short",
    "theme": ["reversal", "momentum"],
    "formula_latex": r"-I(m<r<0)(1+\mathrm{rank}(r))",
    "columns_required": ["close"],
    "extras_required": ["prior_close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    move = panel["close"] / panel["prior_close"] - 1
    median = move.median(axis=1)
    eligible = move.lt(0) & move.gt(median, axis=0)
    ranking = move.rank(axis=1, pct=True)
    return (-1 - ranking).where(eligible, 0).where(move.notna())
