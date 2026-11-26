"""Apply a causal exposure schedule to an unchanged holdings-based ranking."""
import math

import pandas as pd

SCORE_FIELD = 'score_monthly_baseline'
DECISION_FIELD = 'decision_monthly'
TOP_K = 10
BUDGET = 1.0
N_DROP = 1
EXPOSURE_BY_EXECUTION = {'2023-04-03': ('2023-03-31', 1.0), '2023-05-01': ('2023-04-28', 1.0), '2023-06-01': ('2023-05-31', 1.0), '2023-07-03': ('2023-06-30', 1.0), '2023-08-01': ('2023-07-31', 1.0), '2023-09-01': ('2023-08-31', 1.0), '2023-10-02': ('2023-09-29', 1.0), '2023-11-01': ('2023-10-31', 1.0), '2023-12-01': ('2023-11-30', 1.0), '2024-01-02': ('2023-12-29', 1.0), '2024-02-01': ('2024-01-31', 1.0), '2024-03-01': ('2024-02-29', 0.9596944467127007), '2024-04-01': ('2024-03-28', 1.0), '2024-05-01': ('2024-04-30', 0.8604887413195625), '2024-06-03': ('2024-05-31', 1.0), '2024-07-01': ('2024-06-28', 1.0), '2024-08-01': ('2024-07-31', 0.7957837954827025), '2024-09-03': ('2024-08-30', 0.6714173363285588), '2024-10-01': ('2024-09-30', 0.8371639793912349), '2024-11-01': ('2024-10-31', 1.0), '2024-12-02': ('2024-11-29', 0.9429700186500216), '2025-01-02': ('2024-12-31', 0.8249242522971627), '2025-02-03': ('2025-01-31', 0.8711519404451468), '2025-03-03': ('2025-02-28', 0.9654896516236408), '2025-04-01': ('2025-03-31', 0.7017582059914145), '2025-05-01': ('2025-04-30', 0.5323558314096981), '2025-06-02': ('2025-05-30', 0.8301774989797511), '2025-07-01': ('2025-06-30', 1.0), '2025-08-01': ('2025-07-31', 1.0), '2025-09-02': ('2025-08-29', 1.0), '2025-10-01': ('2025-09-30', 1.0), '2025-11-03': ('2025-10-31', 0.9205640702240785), '2025-12-01': ('2025-11-28', 0.8821911645177449), '2026-01-02': ('2025-12-31', 1.0), '2026-02-02': ('2026-01-30', 1.0), '2026-03-02': ('2026-02-27', 0.9408090910858881), '2026-04-01': ('2026-03-31', 0.7489751163588783), '2026-05-01': ('2026-04-30', 1.0), '2026-06-01': ('2026-05-29', 1.0), '2026-07-01': ('2026-06-30', 0.6899506073704265), '2026-08-03': ('2026-07-31', 0.9794837822464155), '2026-09-01': ('2026-08-31', 1.0)}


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
