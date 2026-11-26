import math
ALLOCATION = 'equal'
"""Keep actual eligible holdings, at most one elective replacement each month.

Local equity adaptation, not an NFI signal reproduction. Native engine supplies
lagged scores and actual funded holdings, and owns every trade and cash entry.
"""

import pandas as pd

TOP_K = 3
N_DROP = 1
BUDGET = 0.8


class SignalEngine:
    def generate(self, data_map):
        symbols = sorted(data_map)
        scores = pd.DataFrame(
            {s: f.riskadj_score.where(f.core_member.eq(1) & f.active.eq(1)) for s, f in sorted(data_map.items())}
        )
        ranks = scores.rank(axis=1, ascending=False, method="first")
        strength = (len(symbols) + 1 - ranks).div(len(symbols)).fillna(0.0)
        return {s: strength[s].reindex(f.index) for s, f in data_map.items()}

    def select_rebalance_targets(self, scores, held):
        ranked = sorted((s for s, v in scores.items() if v > 0), key=lambda s: (-scores[s], s))
        if len(ranked) < TOP_K:
            return {}
        incumbents = [s for s in ranked if s in held][:TOP_K]
        protected = set(incumbents[: max(0, len(incumbents) - N_DROP)])
        additions = [s for s in ranked if s not in protected][: TOP_K - len(protected)]
        selected = protected.union(additions)
        if ALLOCATION == "equal":
            return dict.fromkeys(selected, 0.8 / TOP_K)
        return capped_rank_weights(scores, selected, 0.8, TOP_K)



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
