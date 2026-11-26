"""Simple seven-day completed price reversal control."""

__alpha_meta__ = {
    "id": "core_crypto_salience_reversal_7",
    "theme": ["reversal"],
    "formula_latex": r"1-p_t/p_{t-7}",
    "columns_required": ["close"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 8,
    "stage": "research",
}


def compute(panel):
    close = panel["close"]
    complete = close.rolling(8).count().eq(8)
    return (-close.pct_change(7, fill_method=None)).where(complete)
