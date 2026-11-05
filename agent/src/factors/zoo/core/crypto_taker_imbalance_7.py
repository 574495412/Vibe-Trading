"""Seven-day quote-volume-weighted taker-side order-flow imbalance."""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_crypto_taker_imbalance_7",
    "nickname": "加密七日主动成交不平衡",
    "theme": ["volume", "microstructure"],
    "formula_latex": r"2\frac{\sum_{j=0}^{6}Q^{buy}_{t-j}}{\sum_{j=0}^{6}Q_{t-j}}-1",
    "columns_required": ["close"],
    "extras_required": ["quote_volume", "taker_buy_quote_volume"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 7,
    "stage": "research",
    "notes": (
        "Seven completed UTC daily candles: twice the sum of taker-buy quote volume divided "
        "by the sum of total quote volume, minus one. Both inputs must use the same quote "
        "currency and be available at the candle close. This measures aggressive executions "
        "only, not full order-book flow or passive orders. All seven candles must have "
        "finite positive total quote volume and taker-buy quote volume between zero and "
        "total inclusive. The UTC daily grid must be complete; invalid or missing data "
        "remain unknown. This is a research hypothesis, not evidence of trading profits."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Measure the share of aggressive buy versus sell turnover over seven days."""
    close = panel["close"]
    quote = panel["quote_volume"]
    buy = panel["taker_buy_quote_volume"]
    if not all(isinstance(frame, pd.DataFrame) for frame in (close, quote, buy)):
        raise TypeError("close, quote_volume and taker_buy_quote_volume must be DataFrames")
    if any(not close.index.equals(frame.index) or not close.columns.equals(frame.columns) for frame in (quote, buy)):
        raise ValueError("close and volume inputs must have identical index and columns")
    index = close.index
    if not isinstance(index, pd.DatetimeIndex) or index.tz is None or str(index.tz) != "UTC":
        raise ValueError("daily input must have UTC-midnight DatetimeIndex labels")
    if not index.is_unique or not index.is_monotonic_increasing or not close.columns.is_unique:
        raise ValueError("indices must be unique and increasing and columns must be unique")
    if not index.equals(index.normalize()):
        raise ValueError("daily input must have UTC-midnight DatetimeIndex labels")
    if len(index) > 1 and not (index[1:] - index[:-1] == pd.Timedelta(days=1)).all():
        raise ValueError("daily input must use a complete grid; retain gaps as NaN")
    quote = quote.astype(float)
    buy = buy.astype(float)
    valid = np.isfinite(quote) & np.isfinite(buy) & (quote > 0) & (buy >= 0) & (buy <= quote)
    total = quote.where(valid).rolling(7, min_periods=7).sum()
    taker = buy.where(valid).rolling(7, min_periods=7).sum()
    return (2 * taker.div(total) - 1).replace([np.inf, -np.inf], np.nan)
