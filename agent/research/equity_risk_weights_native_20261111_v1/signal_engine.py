"""Keep the native holdings-based selection and allocate the chosen sleeves."""
import math

import pandas as pd

SCORE_FIELD = 'score_monthly_baseline'
DECISION_FIELD = 'decision_monthly'
TOP_K = 10
BUDGET = 1.0
N_DROP = 1
RISK_WEIGHTED = False
DECISION_BY_EXECUTION = {}
PRIOR_RISK = {}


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
        ordered = sorted((symbol for symbol, score in scores.items() if score > 0),
                         key=lambda symbol: (-scores[symbol], symbol))
        if len(ordered) < TOP_K:
            return {}
        incumbents = [symbol for symbol in ordered if symbol in held][:TOP_K]
        protected = set(incumbents[:max(0, len(incumbents) - N_DROP)])
        additions = [symbol for symbol in ordered if symbol not in protected][:TOP_K - len(protected)]
        selected = sorted(protected.union(additions))
        if not RISK_WEIGHTED:
            return dict.fromkeys(selected, BUDGET / TOP_K)
        execution = timestamp.date().isoformat()
        decision = DECISION_BY_EXECUTION[execution]
        if not decision < execution:
            raise ValueError('Risk weights require a prior decision session')
        risk = PRIOR_RISK[decision]
        if any(symbol not in risk or not math.isfinite(risk[symbol]) or risk[symbol] <= 0 for symbol in selected):
            raise ValueError('Selected stock lacks a positive prior-month risk estimate')
        inverse = {symbol: 1 / risk[symbol] for symbol in selected}
        denominator = math.fsum(inverse.values())
        return {symbol: BUDGET * (0.5 / TOP_K + 0.5 * inverse[symbol] / denominator)
                for symbol in selected}
