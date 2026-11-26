"""Seven completed equity-session lottery-return avoidance, local transfer."""

from src.factors.session_lottery import negative_max7

__alpha_meta__ = {
    "id": "core_equity_neg_max_return_7",
    "nickname": "股票七交易日负最大日收益",
    "theme": ["reversal", "volatility"],
    "formula_latex": r"-\max_{j=0}^{6}\log(P_{t-j}/P_{t-j-1})",
    "columns_required": ["close"],
    "universe": ["equity_us", "equity_hk"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 8,
    "stage": "research",
    "notes": (
        "Local equity-session adaptation of core_crypto_neg_max_return_7; "
        "same observation-slot formula, not the crypto UTC-calendar contract. "
        "Use total-return closes on a complete venue grid with gaps retained. "
        "Not a new independent mechanism relative to equity MAX/low-volatility; "
        "deduplicate and evaluate incrementally. Crypto statistical validation "
        "does not transfer to equities or establish profitable account returns."
    ),
}


def compute(panel):
    return negative_max7(panel["close"])
