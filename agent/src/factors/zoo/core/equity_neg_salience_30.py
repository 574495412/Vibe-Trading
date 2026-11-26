"""Thirty equity-session market-relative salience premium, local transfer."""

from src.factors.session_lottery import negative_salience30

__alpha_meta__ = {
    "id": "core_equity_neg_salience_30",
    "nickname": "股票三十交易日负显著性溢价",
    "theme": ["sentiment", "reversal"],
    "formula_latex": r"-[\sum w_jr_j/\sum w_j-\bar r],\ w_j=0.7^{rank_{desc}(s_j)},\ s_j=|r_j-r_{M,j}|/(|r_j|+|r_{M,j}|+0.1)",
    "columns_required": ["close"],
    "extras_required": ["benchmark_close"],
    "universe": ["equity_us", "equity_hk"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 31,
    "stage": "research",
    "notes": (
        "Local session-based adaptation of core_crypto_neg_salience_30. "
        "benchmark_close is an explicitly aligned same-source market TRI panel, "
        "not hardcoded BTC. Average salience ties and original0.7/0.1 constants "
        "are retained; no sign or threshold fitting. Complete venue sessions "
        "and publication/corporate-action clocks remain caller responsibilities. "
        "Research-stage only; not original-paper reproduction, inherited "
        "crypto validation, independent alpha or execution approval."
    ),
}


def compute(panel):
    return negative_salience30(panel["close"], panel["benchmark_close"])
