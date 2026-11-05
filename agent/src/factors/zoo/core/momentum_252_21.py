"""12-1 total-return momentum on actual equity sessions."""

__alpha_meta__ = {
    "id": "core_momentum_252_21",
    "nickname": "美股 12–1 总回报动量",
    "theme": ["momentum"],
    "formula_latex": r"\prod_{j=t-251}^{t-21}(1+r_j)-1",
    "columns_required": ["close"],
    "extras_required": ["cash_dividend", "split_ratio"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 253,
    "notes": "Nominal close; dividend in current-share units and split ratio effective that session. "
    "Use actual sessions; explicit 0 dividend/1 split only when known. "
    "At row t use endpoints t-252 to t-21, matching frozen US momentum. "
    "Raw score only; ranking, top quintile and portfolio budgets are strategy policy. "
    "Conditional candidate; cohort and historical data vintage limits remain.",
}


def compute(panel):
    import numpy as np

    close = panel["close"].where(panel["close"] > 0)
    split = panel["split_ratio"].where(panel["split_ratio"] > 0)
    dividend = panel["cash_dividend"].where(panel["cash_dividend"] >= 0)
    growth = (close + dividend) * split / close.shift(1)
    return growth.rolling(231, min_periods=231).apply(np.prod, raw=True).shift(21) - 1
