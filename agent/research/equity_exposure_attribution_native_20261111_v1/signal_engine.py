"""Original ranks with a historical target budget schedule."""
from pathlib import Path

import pandas as pd

TOP_K = 10
BUDGET = 1.0
N_DROP = 1
BUDGET_BY_EXECUTION = {}


class SignalEngine:
    def generate(self, data_map):
        panel = pd.read_csv(Path(__file__).with_name("score_panel.csv"), index_col=0,
                            parse_dates=True, float_precision="round_trip")
        if not panel.index.is_unique or not panel.columns.is_unique or not panel.index.is_monotonic_increasing:
            raise ValueError("Malformed frozen score panel")
        symbols = sorted(data_map)
        scores = pd.DataFrame({symbol:panel[symbol].reindex(data_map[symbol].index)
                               if symbol in panel else pd.Series(float("nan"),index=data_map[symbol].index)
                               for symbol in symbols})
        rank = scores.rank(axis=1, ascending=False, method="first")
        strength = (len(symbols) + 1 - rank).div(len(symbols)).fillna(0.)
        return {symbol: strength[symbol].reindex(data_map[symbol].index) for symbol in symbols}

    def select_rebalance_targets_at(self, scores, held, timestamp):
        ranked = sorted((symbol for symbol, value in scores.items() if value > 0),
                        key=lambda symbol: (-scores[symbol], symbol))
        if len(ranked) < TOP_K:
            return {}
        incumbents = [symbol for symbol in ranked if symbol in held][:TOP_K]
        protected = set(incumbents[:max(0, len(incumbents) - N_DROP)])
        entrants = [symbol for symbol in ranked if symbol not in protected][:TOP_K-len(protected)]
        budget = BUDGET_BY_EXECUTION[timestamp.strftime("%Y-%m-%d")]
        return dict.fromkeys(sorted(protected.union(entrants)), budget/TOP_K)
