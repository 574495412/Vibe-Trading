"""One frozen whole-share tracking rule. No return inputs or parameter search."""
from decimal import Decimal as D


def quantities(nav, weights, closes, mode='baseline'):
    nav = D(nav)
    weights = {s: D(w) for s, w in weights.items() if D(w) > 0}
    targets = {s: nav * w for s, w in weights.items()}
    floors = {s: int(targets[s] / D(closes[s])) for s in weights}
    result = dict(floors)
    budget = sum(targets.values(), D(0))
    remaining = budget - sum(D(closes[s]) * q for s, q in result.items())
    # At most one extra share per symbol; accept only a strict reduction in
    # squared dollar target error and only within the unchanged gross budget.
    gains = {}
    for s in weights:
        price = D(closes[s]); error = targets[s] - price * floors[s]
        gains[s] = error ** 2 - (error - price) ** 2
    if mode == 'tracking_rounding':
        for s in sorted(gains, key=lambda s: (-gains[s], s)):
            if gains[s] > 0 and D(closes[s]) <= remaining:
                result[s] += 1
                remaining -= D(closes[s])
    elif mode != 'baseline':
        raise ValueError('Unregistered rounding mode')
    assert remaining >= 0
    assert all(floors[s] <= result[s] <= floors[s] + 1 for s in weights)
    return result, {'floor_quantities': floors, 'target_quantities': result,
                    'budget': str(budget), 'unused_target_budget': str(remaining),
                    'squared_error_before': str(sum((targets[s]-D(closes[s])*floors[s])**2 for s in weights)),
                    'squared_error_after': str(sum((targets[s]-D(closes[s])*result[s])**2 for s in weights))}
