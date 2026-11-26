"""Original holdings-aware dropout rule; native engine owns all funding/fills."""
import pandas as pd

SCORE_FIELD = 'score_monthly_combined'
DECISION_FIELD = 'decision_monthly'
TOP_K = 10
BUDGET = 1.0
N_DROP = 1


class SignalEngine:
    def generate(self, data_map):
        symbols = sorted(data_map)
        scores = pd.DataFrame({s: data_map[s][SCORE_FIELD].where(data_map[s][DECISION_FIELD].eq(1)) for s in symbols})
        rank = scores.rank(axis=1, ascending=False, method='first')
        strength = (len(symbols) + 1 - rank).div(len(symbols)).fillna(0.0)
        return {s: strength[s].reindex(data_map[s].index) for s in symbols}

    def select_rebalance_targets(self, scores, held):
        ranked = sorted((s for s, score in scores.items() if score > 0), key=lambda s: (-scores[s], s))
        if len(ranked) < TOP_K:
            return {}
        incumbents = [s for s in ranked if s in held][:TOP_K]
        protected = set(incumbents[:max(0, len(incumbents) - N_DROP)])
        additions = [s for s in ranked if s not in protected][:TOP_K - len(protected)]
        return dict.fromkeys(protected.union(additions), BUDGET / TOP_K)
