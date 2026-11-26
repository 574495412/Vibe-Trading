"""Same-slot relative-volume momentum."""

import numpy as np

__alpha_meta__ = {
    "id": "core_crypto_session_volume_momentum",
    "formula_latex": r"(C/O-1)\log(1+V/\mathrm{median}_{s,28d}V)",
    "theme": ["momentum"],
    "columns_required": ["close", "open"],
    "universe": ["crypto", "futures"],
    "frequency": ["4h"],
    "decay_horizon": 1,
    "min_warmup_bars": 1,
    "stage": "research",
    "extras_required": ["volume","same_slot_median"],
}


def compute(panel):
    move = panel["close"] / panel["open"] - 1
    return move * np.log1p(panel["volume"] / panel["same_slot_median"])
