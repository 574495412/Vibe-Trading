"""Original funded Top10/drop1 with locally native frontier allocation."""
import math
import pandas as pd
from backtest.loaders.hrp_inputs import load_hrp_history, hrp_price_window
from src.quantlib.portfolio import compounded_sample_moments, long_only_frontier

POLICY = 'baseline'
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
        if POLICY in {'max_sharpe', 'min_volatility'}:
            self.risk_price, self.risk_events = load_hrp_history(
                RISK_PRICE_PATH, RISK_PRICE_SHA256, RISK_EVENT_PATH, RISK_EVENT_SHA256)
        return {s: strength[s].reindex(data_map[s].index) for s in symbols}

    def select_rebalance_targets_from_state(self, scores, state, timestamp):
        ordered = sorted((s for s, v in scores.items() if v > 0),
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
            raise ValueError('Original prior-close budget required')
        if POLICY == 'baseline':
            return dict.fromkeys(selected, budget/10.)
        if POLICY not in {'max_sharpe', 'min_volatility'}:
            raise ValueError('Unknown allocation policy')
        window = hrp_price_window(self.risk_price, self.risk_events, selected,
                                 as_of=decision, lookback=252, min_observations=126)
        mu, cov = compounded_sample_moments(window, frequency=252)
        weights, _ = long_only_frontier(cov, mu, objective=POLICY, risk_free_rate=0.)
        return {s: float(weights[s])*budget for s in selected}
