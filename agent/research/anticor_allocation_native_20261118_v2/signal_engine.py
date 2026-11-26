"""Native funded Top10/drop1 with a frozen single-expert ANTICOR allocation."""
import math
import pandas as pd
from backtest.loaders.hrp_inputs import load_hrp_history
from backtest.loaders.anticor_inputs import anticorrelation_relative_history
from src.quantlib.anticor_stable_allocation import anticorrelation_stable_allocation

EXPOSURE_BY_EXECUTION = {}
RISK_PRICE_PATH = ''
RISK_PRICE_SHA256 = ''
RISK_EVENT_PATH = ''
RISK_EVENT_SHA256 = ''


class SignalEngine:
    def generate(self, data_map):
        symbols = sorted(data_map)
        raw = pd.DataFrame({s: data_map[s]['score_monthly_baseline'].where(
            data_map[s]['decision_monthly'].eq(1)) for s in symbols})
        ranks = raw.rank(axis=1, ascending=False, method='first')
        strength = (len(symbols)+1-ranks).div(len(symbols)).fillna(0.)
        self.price, self.events = load_hrp_history(
            RISK_PRICE_PATH, RISK_PRICE_SHA256, RISK_EVENT_PATH, RISK_EVENT_SHA256)
        return {s: strength[s].reindex(data_map[s].index) for s in symbols}

    def select_rebalance_targets_from_state(self, scores, state, timestamp):
        ordered = sorted((s for s, value in scores.items() if value > 0),
                         key=lambda s: (-scores[s], s))
        if len(ordered) < 10:
            return {}
        incumbents = [s for s in ordered if s in state['positions']][:10]
        protected = set(incumbents[:max(0, len(incumbents)-1)])
        additions = [s for s in ordered if s not in protected][:10-len(protected)]
        selected = sorted(protected.union(additions))
        execution = timestamp.date().isoformat()
        decision, budget = EXPOSURE_BY_EXECUTION[execution]
        if decision >= execution or not math.isfinite(budget) or not .5 <= budget <= 1.:
            raise ValueError('Original completed-close budget required')
        history = anticorrelation_relative_history(self.price, self.events, selected, as_of=decision)
        weights, _ = anticorrelation_stable_allocation(history, window=30)
        # Source recursive weights are neither price-drifted nor renormalized.
        return {s: float(weights[s])*budget for s in selected}
