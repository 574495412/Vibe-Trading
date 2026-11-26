"""Negative return for the immediately completed UTC day."""

__alpha_meta__ = {
    "id": "core_crypto_weekday_daily_reversal",
    "theme": ["reversal"],
    "formula_latex": r"-r_{i,t-1}",
    "columns_required": ["close"],
    "extras_required": ["last_day"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
}


def compute(panel):
    return -panel["last_day"]
