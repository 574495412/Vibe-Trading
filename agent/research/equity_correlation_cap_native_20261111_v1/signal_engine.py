"""Original ranks with an optional timestamped portfolio correlation constraint."""
from pathlib import Path

import numpy as np
import pandas as pd

TOP_K = 10
BUDGET = 1.0
N_DROP = 1
CAP_ENABLED = False


class SignalEngine:
    def generate(self, data_map):
        panel = pd.read_csv(Path(__file__).with_name("score_panel.csv"), index_col=0,
                            parse_dates=True, float_precision="round_trip")
        if not panel.index.is_unique or not panel.columns.is_unique or not panel.index.is_monotonic_increasing:
            raise ValueError("Malformed frozen score panel")
        if CAP_ENABLED:
            with np.load(Path(__file__).with_name("correlation_pairs.npz"), allow_pickle=False) as pairs:
                self.symbol_index = {symbol: index for index, symbol in enumerate(pairs["symbols"])}
                self.blocked = dict(zip(pairs["executions"], pairs["blocked"], strict=True))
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
        if CAP_ENABLED:
            matrix = self.blocked[timestamp.strftime("%Y-%m-%d")]
            incumbents = self.compatible_subset(ranked, held, [], matrix)
            protected = incumbents[:max(0, len(incumbents) - N_DROP)]
            selected = self.compatible_subset(ranked, set(ranked), protected, matrix)
        else:
            incumbents = [symbol for symbol in ranked if symbol in held][:TOP_K]
            protected = set(incumbents[:max(0, len(incumbents) - N_DROP)])
            entrants = [symbol for symbol in ranked if symbol not in protected][:TOP_K-len(protected)]
            selected = protected.union(entrants)
        return dict.fromkeys(sorted(selected), BUDGET/TOP_K)

    def compatible_subset(self, ranked, allowed, seed, matrix):
        selected = list(seed)
        indexes = [self.symbol_index[symbol] for symbol in selected]
        for symbol in ranked:
            if len(selected) == TOP_K:
                break
            if symbol not in allowed or symbol in selected:
                continue
            candidate = self.symbol_index[symbol]
            if not matrix[candidate, indexes].any():
                selected.append(symbol)
                indexes.append(candidate)
        return selected
