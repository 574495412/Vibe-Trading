"""Original funded Top10/drop1; only the frozen common macro budget changes."""
import math
import pandas as pd

EXPOSURE_BY_EXECUTION = {}


class SignalEngine:
    def generate(self, data_map):
        symbols = sorted(data_map)
        raw = pd.DataFrame({symbol: data_map[symbol]['score_monthly_baseline'].where(
            data_map[symbol]['decision_monthly'].eq(1)) for symbol in symbols})
        ranks = raw.rank(axis=1, ascending=False, method='first')
        strength = (len(symbols)+1-ranks).div(len(symbols)).fillna(0.)
        return {s: strength[s].reindex(data_map[s].index) for s in symbols}

    def select_rebalance_targets_from_state(self, scores, state, timestamp):
        ordered = sorted((s for s, value in scores.items() if value > 0),
                         key=lambda s: (-scores[s], s))
        if len(ordered) < 10:
            return {}
        held = {s for s, position in state['positions'].items() if position['size'] > 1e-9}
        incumbents = [s for s in ordered if s in held][:10]
        protected = set(incumbents[:max(0, len(incumbents)-1)])
        additions = [s for s in ordered if s not in protected][:10-len(protected)]
        selected = sorted(protected.union(additions))
        execution = timestamp.date().isoformat()
        decision, budget = EXPOSURE_BY_EXECUTION[execution]
        if decision >= execution or not math.isfinite(budget) or not .5 <= budget <= 1.:
            raise ValueError('Known prior-session frozen risk budget required')
        return dict.fromkeys(selected, budget/10.)
