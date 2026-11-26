"""Rank Registry-derived decision scores; native engine owns every transaction."""

import pandas as pd

SCORE_FIELD = "score_21_fixed"
DECISION_FIELD = "decision_21"
TOP_K = 10
BUDGET = 1.0


class SignalEngine:
    def generate_target_panel(self, data_map):
        symbols = sorted(data_map)
        scores = pd.DataFrame({s: data_map[s][SCORE_FIELD] for s in symbols})
        rank = scores.rank(axis=1, ascending=False, method="first")
        selected = rank.le(TOP_K) & scores.notna()
        selected &= scores.notna().sum(axis=1).ge(TOP_K).to_numpy()[:, None]
        # No ffill of an individual stock score: that would turn a newly
        # ineligible stock into a stale eligible candidate. Only whole target
        # rows are held, and trades are constrained by the native rebalance mask.
        decisions = pd.DataFrame({s: f[DECISION_FIELD] for s, f in data_map.items()}).eq(1).any(axis=1)
        targets = (selected.astype(float) * (BUDGET / TOP_K)).loc[decisions].reindex(scores.index).ffill().fillna(0.0)
        return targets

    def generate(self, data_map):
        targets = self.generate_target_panel(data_map)
        symbols = sorted(data_map)
        return {symbol: targets[symbol].reindex(data_map[symbol].index).fillna(0.0) for symbol in symbols}
