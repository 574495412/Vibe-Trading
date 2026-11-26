"""APEX's price and trend condition, used without its volume threshold."""

__alpha_meta__ = {
    "id": "core_apex_breakout",
    "theme": ["momentum"],
    "formula_latex": r"1[C_t > max H_{t-1080:t-1}, C_t>SMA_{50}>SMA_{200}]",
    "columns_required": ["high", "low", "close", "volume"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1081,
    "stage": "research",
    "notes": "Ablation of APEX walkforward.py at 4fe0d293. Native predictive diagnostic only.",
}


def compute(panel):
    close = panel["close"]
    high_reference = panel["high"].shift(1).rolling(1080).max()
    sma50 = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()
    ready = (
        high_reference.notna() & sma200.notna()
        & panel["low"].rolling(14).min().notna() & panel["volume"].rolling(20).mean().notna()
    )
    condition = (close > high_reference) & (close > sma50) & (sma50 > sma200)
    return condition.astype(float).where(ready)
