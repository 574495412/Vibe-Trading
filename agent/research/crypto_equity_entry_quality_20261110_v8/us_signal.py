ENTRY_QUALITY = "off"
import math
ALLOCATION = 'equal'
"""Hold ten equally weighted names, limiting elective replacements at each rebalance."""

import pandas as pd

TOP_K = 10
N_DROP = 1


class SignalEngine:
    def generate(self, data_map):
        quality = pd.DataFrame({s: f.entry_adx14 for s, f in data_map.items()})
        self._entry_quality = {s: quality[s].shift(1) for s in quality}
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

    def select_rebalance_targets_at(self, scores, held, timestamp):
        if ENTRY_QUALITY == "off":
            return self.select_rebalance_targets(scores, held)
        quality = {s: values.loc[timestamp] for s, values in self._entry_quality.items()}
        return quality_targets(scores, held, quality, TOP_K, 1.0)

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
        selected = protected.union(additions)
        if ALLOCATION == "equal":
            return dict.fromkeys(selected, 1.0 / TOP_K)
        return capped_rank_weights(scores, selected, 1.0, TOP_K)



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



def quality_targets(scores, held, quality, count, budget):
    """Keep eligible incumbents; admit new names only with finite ADX>=25.

    At most one elective replacement. Missing slots remain cash rather than
    causing an incumbent liquidation or redistributing its notional budget.
    """
    if count < 1 or not 0 < budget <= 1:
        raise ValueError("Invalid target count or gross budget")
    allowed = []
    for symbol, score in scores.items():
        q = quality.get(symbol, float("nan"))
        if math.isfinite(score) and score > 0 and (symbol in held or (math.isfinite(q) and q >= 25)):
            allowed.append(symbol)
    ranked = sorted(allowed, key=lambda s: (-scores[s], s))
    incumbents = [s for s in ranked if s in held][:count]
    protected = set(incumbents[:max(0, len(incumbents) - 1)])
    selected = protected.union([s for s in ranked if s not in protected][:count - len(protected)])
    return dict.fromkeys(selected, budget / count)
