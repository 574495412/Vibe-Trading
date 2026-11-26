"""Research-stage signed directional movement; not unsigned ADX."""

from src.factors.session_directional import directional_balance14

__alpha_meta__ = {
    "id": "core_equity_directional_balance_14",
    "nickname": "股票十四交易日正负方向差",
    "theme": ["momentum", "quality"],
    "formula_latex": r"DI^+_{14}-DI^-_{14}",
    "columns_required": ["high", "low", "close"],
    "extras_required": [],
    "universe": ["equity_us", "equity_hk"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 15,
    "stage": "research",
    "notes": "Local session-clock Python Wilder +DI14 minus -DI14;TA-Lib0.8.1 numerical reference. "
        "Directional input,not inherited crypto profit evidence. Same-basis HLC;complete venue sessions;"
        "gaps restart15 observations. Total-return-adjusted HLC is a feature basis,not executable quotes. "
        "Raw factor analysis,conditional portfolio effects and independent validation remain separate.",
}


def compute(panel):
    return directional_balance14(panel["high"], panel["low"], panel["close"])
