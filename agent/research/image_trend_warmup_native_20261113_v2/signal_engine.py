"""Apply a causal exposure schedule to an unchanged holdings-based ranking."""
import math

import pandas as pd

SCORE_FIELD = 'score_monthly_baseline'
DECISION_FIELD = 'decision_monthly'
TOP_K = 10
BUDGET = 1.0
N_DROP = 1
EXPOSURE_BY_EXECUTION = {}


class SignalEngine:
    def generate(self, data_map):
        symbols = sorted(data_map)
        scores = pd.DataFrame({
            symbol: data_map[symbol][SCORE_FIELD].where(data_map[symbol][DECISION_FIELD].eq(1))
            for symbol in symbols
        })
        rank = scores.rank(axis=1, ascending=False, method='first')
        strength = (len(symbols) + 1 - rank).div(len(symbols)).fillna(0.0)
        return {symbol: strength[symbol].reindex(data_map[symbol].index) for symbol in symbols}

    def select_rebalance_targets_at(self, scores, held, timestamp):
        ordered = sorted((symbol for symbol,score in scores.items() if score > 0),
                         key=lambda symbol: (-scores[symbol],symbol))
        if len(ordered) < TOP_K:
            return {}
        incumbents = [symbol for symbol in ordered if symbol in held][:TOP_K]
        protected = set(incumbents[:max(0,len(incumbents)-N_DROP)])
        additions = [symbol for symbol in ordered if symbol not in protected][:TOP_K-len(protected)]
        execution = timestamp.date().isoformat()
        decision,multiplier = EXPOSURE_BY_EXECUTION[execution]
        if decision >= execution or not math.isfinite(multiplier) or not .5 <= multiplier <= 1.:
            raise ValueError('A valid earlier completed exposure observation is required')
        return dict.fromkeys(sorted(protected.union(additions)),BUDGET*multiplier/TOP_K)
