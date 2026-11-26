"""Hold ten equally weighted names, limiting elective replacements at each rebalance."""

import pandas as pd

TOP_K = 10
N_DROP = 1


class SignalEngine:
    def generate(self, data_map):
        symbols = sorted(data_map)
        scores = pd.DataFrame(
            {
                symbol: data_map[symbol].score_MOM.where(
                    data_map[symbol].eligible.eq(1) & data_map[symbol].score_HIGH.notna()
                )
                for symbol in symbols
            }
        )
        # The original shared eligibility mask is kept in both arms. Scores
        # encode order only, leaving zero to represent ineligible names.
        ranks = scores.rank(axis=1, ascending=False, method="first")
        strength = (len(symbols) + 1 - ranks).div(len(symbols)).fillna(0.0)
        return {symbol: strength[symbol].reindex(data_map[symbol].index) for symbol in symbols}

    def select_rebalance_targets(self, scores, held):
        ranked = sorted(
            (symbol for symbol, score in scores.items() if score > 0), key=lambda symbol: (-scores[symbol], symbol)
        )
        if len(ranked) < TOP_K:
            return {}
        incumbents = [symbol for symbol in ranked if symbol in held][:TOP_K]
        protected = set(incumbents[: max(0, len(incumbents) - N_DROP)])
        slots = TOP_K - len(protected)
        additions = [symbol for symbol in ranked if symbol not in protected][:slots]
        return dict.fromkeys(protected.union(additions), 1.0 / TOP_K)
