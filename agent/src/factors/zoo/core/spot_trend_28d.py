"""28-day BTC/ETH spot momentum from completed daily candles."""

__alpha_meta__ = {
    "id": "core_spot_trend_28d",
    "nickname": "BTC/ETH 28 日现货趋势",
    "theme": ["momentum"],
    "formula_latex": r"close_t/close_{t-28}-1",
    "columns_required": ["close"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 29,
    "notes": "Complete UTC daily grid; missing days must remain NaN rows. Score at completed candle t, "
    "available after its close. Strategy selects Monday 00:05 UTC using the prior day's "
    "score; strictly positive gives 40% per BTC/ETH, otherwise cash. "
    "Not the hourly replay variant. Weekday sensitivity and drawdowns remain; "
    "Binance/OKX replication is not independent-asset evidence.",
}


def compute(panel):
    import pandas as pd

    close = panel["close"].where(panel["close"] > 0)
    index = close.index
    if index.tz is None or str(index.tz) != "UTC" or not index.equals(index.normalize()):
        raise ValueError("Spot input requires UTC midnight daily candle labels")
    if len(index) > 1 and not (index[1:] - index[:-1] == pd.Timedelta(days=1)).all():
        raise ValueError("Spot input requires a complete daily grid; retain gaps as NaN")
    return close / close.shift(28) - 1
