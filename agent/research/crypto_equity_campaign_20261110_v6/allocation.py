"""Pure target-weight adaptation; every order/fill remains in the native engine."""

import math


def capped_rank_weights(scores, selected, budget, count):
    selected = sorted(selected)
    if len(selected) != count or not 0 < budget <= 1:
        raise ValueError("Require a full selected set and a valid long-only budget")
    if not all(math.isfinite(scores[s]) and scores[s] > 0 for s in selected):
        raise ValueError("Positive finite lagged rank strengths required")
    cap = 2 * budget / count
    result = {}
    remaining = budget
    active = list(selected)
    while active:
        denominator = math.fsum(scores[s] for s in active)
        proposals = {s: remaining * scores[s] / denominator for s in active}
        capped = [s for s in active if proposals[s] > cap]
        if not capped:
            result.update(proposals)
            break
        for s in capped:
            result[s] = cap
            remaining -= cap
        active = [s for s in active if s not in capped]
    return result
