"""APEX's completed 4h entry condition from a pinned public implementation."""

__alpha_meta__ = {
    "id": "core_apex_volume_breakout",
    "theme": ["momentum", "volume"],
    "formula_latex": r"1[C_t > max H_{t-1080:t-1}, C_t>SMA_{50}>SMA_{200}, V_t>1.5SMA_{20}(V)]",
    "columns_required": ["high", "low", "close", "volume"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1081,
    "stage": "research",
    "notes": "APEX walkforward.py at 4fe0d293. 20-bar volume mean includes the signal bar.",
}


def compute(panel):
    close, volume = panel["close"], panel["volume"]
    high_reference = panel["high"].shift(1).rolling(1080).max()
    sma50 = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()
    avg_volume = volume.rolling(20).mean()
    ready = (
        high_reference.notna() & sma200.notna()
        & panel["low"].rolling(14).min().notna() & avg_volume.notna()
    )
    condition = (
        (close > high_reference) & (close > sma50) & (sma50 > sma200)
        & (volume > 1.5 * avg_volume)
    )
    return condition.astype(float).where(ready)
