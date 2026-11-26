"""Frozen chart classifier score under a separately declared native image contract."""
import numpy as np

__alpha_meta__ = {
    "id": "core_chart_up_probability_20",
    "theme": ["momentum", "reversal"],
    "formula_latex": r"P_{\theta_{2022}}(R_{20}>0\mid I^{OHLCV,MA20}_{20})",
    "columns_required": ["close"],
    "extras_required": ["chart_up_probability_20"],
    "universe": ["equity_us"],
    "frequency": ["1M"],
    "min_warmup_bars": 0,
    "decay_horizon": 20,
    "stage": "research",
    "notes": "Local explicit39session nominal-price/event-mask renderer and restricted fixed2022 "
             "checkpoint inference. Not author-pixel-certified or source decile portfolio replication. "
             "Predictive class probability is not expected return;20day forecast differs from monthly "
             "funded rebalance. No source Python import,threshold tuning or sourcevalidation-loss repair. "
             "Native chart_image_inputs and frozen_chart_model own input/model custody;unknown windows "
             "remain missing. Checkpoint training receipt/license/firstseen not certified. Research only.",
}


def compute(panel):
    value=panel["chart_up_probability_20"].astype(float)
    return value.where(np.isfinite(value) & value.ge(0) & value.le(1))
