"""Negative admitted NT-notification presence; source coverage is caller-owned."""

import numpy as np

__alpha_meta__ = {
    "id": "core_neg_nt_notification_presence",
    "theme": ["quality"],
    "formula_latex": r"-1\{\mathrm{admitted\ original\ NT\ exists\ at\ ages\ }3{:}182\}",
    "columns_required": ["close"],
    "extras_required": ["nt_notification_presence"],
    "universe": ["equity_us"],
    "frequency": ["1M"],
    "min_warmup_bars": 0,
    "decay_horizon": 182,
    "stage": "research",
    "notes": "Local binary notification-risk characteristic inspired by Bartov/Konchitchki2017;not first-time sample or CRSP return replication. "
    "Input owner validates exact issuer, original forms, clocks and source coverage;zero requires complete source,unknown stays missing.",
}


def compute(panel):
    value = panel["nt_notification_presence"]
    return -value.astype(float).where(np.isfinite(value) & value.isin([0, 1]))
