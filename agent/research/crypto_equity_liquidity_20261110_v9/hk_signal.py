"""Local HK new-admission liquidity hypothesis, native monthly cash execution."""
import math
import pandas as pd

LIQUIDITY_FILTER = "off"
TOP_K = 3
N_DROP = 1
BUDGET = .8


class SignalEngine:
    def generate(self, data_map):
        volume = pd.DataFrame({s: f.entry_turnover20.where(f.core_member.eq(1)) for s, f in data_map.items()})
        self._liquidity = {s: volume[s].shift(1) for s in volume}
        symbols = sorted(data_map)
        scores = pd.DataFrame(
            {s: f.riskadj_score.where(f.core_member.eq(1) & f.active.eq(1)) for s, f in sorted(data_map.items())}
        )
        ranks = scores.rank(axis=1, ascending=False, method="first")
        strength = (len(symbols) + 1 - ranks).div(len(symbols)).fillna(0.)
        return {s: strength[s].reindex(f.index) for s, f in data_map.items()}

    def select_rebalance_targets_at(self, scores, held, timestamp):
        if LIQUIDITY_FILTER == "off":
            return self.select_rebalance_targets(scores, held)
        liquidity = {s: values.loc[timestamp] for s, values in self._liquidity.items()}
        return liquidity_targets(scores, held, liquidity)

    def select_rebalance_targets(self, scores, held):
        ranked = sorted((s for s, v in scores.items() if v > 0), key=lambda s: (-scores[s], s))
        if len(ranked) < TOP_K:
            return {}
        incumbent = [s for s in ranked if s in held][:TOP_K]
        protected = set(incumbent[:max(0, len(incumbent) - N_DROP)])
        additions = [s for s in ranked if s not in protected][:TOP_K - len(protected)]
        return dict.fromkeys(protected.union(additions), BUDGET / TOP_K)


def liquidity_targets(scores, held, liquidity, count=3, budget=.8, admitted_count=5):
    """Only new names need top-five known turnover; preserve eligible holdings."""
    liquid = sorted((s for s, value in liquidity.items() if math.isfinite(value) and value > 0),
                    key=lambda s: (-liquidity[s], s))[:admitted_count]
    allowed = set(liquid) | set(held)
    ranked = sorted((s for s, score in scores.items() if math.isfinite(score) and score > 0 and s in allowed),
                    key=lambda s: (-scores[s], s))
    incumbents = [s for s in ranked if s in held][:count]
    protected = set(incumbents[:max(0, len(incumbents) - 1)])
    selected = protected.union([s for s in ranked if s not in protected][:count - len(protected)])
    return dict.fromkeys(selected, budget / count)
