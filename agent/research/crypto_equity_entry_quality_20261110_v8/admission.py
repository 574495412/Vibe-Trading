"""Fixed entry-only quality gate; no account pricing or execution."""

import math


def quality_targets(scores, held, quality, count, budget):
    """Keep eligible incumbents; admit new names only with finite ADX>=25.

    At most one elective replacement. Missing slots remain cash rather than
    causing an incumbent liquidation or redistributing its notional budget.
    """
    if count < 1 or not 0 < budget <= 1:
        raise ValueError("Invalid target count or gross budget")
    allowed = []
    for symbol, score in scores.items():
        q = quality.get(symbol, float("nan"))
        if math.isfinite(score) and score > 0 and (symbol in held or (math.isfinite(q) and q >= 25)):
            allowed.append(symbol)
    ranked = sorted(allowed, key=lambda s: (-scores[s], s))
    incumbents = [s for s in ranked if s in held][:count]
    protected = set(incumbents[:max(0, len(incumbents) - 1)])
    selected = protected.union([s for s in ranked if s not in protected][:count - len(protected)])
    return dict.fromkeys(selected, budget / count)
