"""Unsigned equity-session ADX, research-stage crypto entry-quality transfer."""

from src.factors.session_trend import adx14

__alpha_meta__ = {
    "id": "core_equity_adx_14",
    "nickname": "股票十四交易日ADX趋势强度",
    "theme": ["momentum", "quality"],
    "formula_latex": r"ADX_{14}=WilderMean_{14}(100|DI^+_{14}-DI^-_{14}|/(DI^+_{14}+DI^-_{14}))",
    "columns_required": ["high", "low", "close"],
    "extras_required": [],
    "universe": ["equity_us", "equity_hk"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 28,
    "stage": "research",
    "notes": (
        "Local Python Wilder ADX14, numerical reference TA-Lib0.8.1/unstable0. "
        "Unsigned trend strength is not an upward-direction signal or inherited crypto alpha. "
        "Require complete venue sessions and consistent same-basis HLC; gaps restart28-bar warmup. "
        "Causal total-return-adjusted HLC may be supplied for corporate continuity; not executable prices. "
        "ADX>=25 is one fixed local crypto admission hypothesis whose source failed later acceptance. "
        "Factor analysis, conditional account performance and independent validation remain separate."
    ),
}


def compute(panel):
    return adx14(panel["high"], panel["low"], panel["close"])
