"""Frozen local flow hypothesis on reported off-exchange execution fractions."""

import numpy as np

__alpha_meta__ = {
    "id": "core_neg_finra_short_ratio_21",
    "nickname": "Negative FINRA off-exchange short fraction,21sessions",
    "theme": ["sentiment"],
    "formula_latex": r"-\frac{1}{21}\sum_{k=0}^{20}\frac{SV_{i,t-k}}{TV_{i,t-k}}",
    "columns_required": ["close"],
    "extras_required": ["finra_short_volume", "finra_total_volume"],
    "universe": ["equity_us"], "frequency": ["1D"],
    "decay_horizon": 21, "min_warmup_bars": 21, "stage": "research",
    "notes": "Local hypothesis,not a published FINRA trading strategy or short-interest signal. "
        "ShortVolume includes short-exempt volume;never add it again. Each daily denominator is the "
        "same-file consolidated TRF/ADF total,not exchange or Yahoo volume. Equal mean of daily "
        "fractions avoids mixing raw share units across days. All21 actual exchange sessions "
        "required;source/identity/event admission and delayed publication clocks belong to the "
        "native input owner. Current capture is not historical first-seen certification.",
}


def compute(panel):
    short, total = panel["finra_short_volume"], panel["finra_total_volume"]
    good = np.isfinite(short) & np.isfinite(total) & short.ge(0) & total.gt(0) & short.le(total)
    ratio = short.where(good).div(total.where(good))
    return -ratio.rolling(21, min_periods=21).mean()
