"""Local native SignalEngine adapter for the frozen HK 63-session tilt.

Research selection is deliberately separate from broker execution. This module
computes targets only; fills and cash belong to the native broker-paper journal.
"""
import pandas as pd

from src.factors.registry import Registry
from src.factors.horizon_research import market_states

STRATEGY = 'hk_lowvol_riskadj_tilt_63'
FACTORS = ('core_low_volatility_63', 'core_risk_adjusted_momentum_252_21')


def scores(close, benchmark):
    registry = Registry()
    a, b = [registry.compute(name, {'close': close}) for name in FACTORS]
    common = close.notna() & a.notna() & b.notna()
    a, b = a.where(common), b.where(common)
    states = market_states(benchmark).state
    w = states.map({'trend': .25, 'range': .5, 'risk': .75}).astype(float)
    return a.rank(axis=1, pct=True).mul(w, axis=0) + b.rank(axis=1, pct=True).mul(1-w, axis=0), states


class SignalEngine:
    """Same sorted-symbol tie policy, Top 5 and cash retention as v4."""
    def generate_target_panel(self, data_map):
        panel = pd.DataFrame({s: f['score_tilt'] for s, f in sorted(data_map.items())})
        selected = panel.rank(axis=1, ascending=False, method='first').le(5) & panel.notna()
        selected &= panel.notna().sum(axis=1).ge(5).to_numpy()[:, None]
        decisions = pd.DataFrame({s: f['decision_full_63_0'] for s, f in data_map.items()}).eq(1).any(axis=1)
        return (selected.astype(float)*.16).loc[decisions].reindex(panel.index).ffill().fillna(0.)

    def generate(self, data_map):
        panel = self.generate_target_panel(data_map)
        return {s: panel[s].reindex(f.index).fillna(0.) for s, f in data_map.items()}
