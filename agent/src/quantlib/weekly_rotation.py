"""Published active C selection variant using actual native held symbols."""

import math


def weekly_rotation_weights(ranking, rsi3, held, *, market_allowed, require_entry_dip=True):
    if type(market_allowed) is not bool or type(require_entry_dip) is not bool:
        raise ValueError("Known market and entry-ablation switches required")
    ordered = sorted((s for s, v in ranking.items() if math.isfinite(v)), key=lambda s: (-ranking[s], s))
    if not market_allowed:
        return {}
    top = ordered[:10]
    selected = [
        s
        for s in top
        if s in held or not require_entry_dip or (math.isfinite(rsi3.get(s, float("nan"))) and rsi3[s] < 50.0)
    ]
    return dict.fromkeys(selected, 0.1)
