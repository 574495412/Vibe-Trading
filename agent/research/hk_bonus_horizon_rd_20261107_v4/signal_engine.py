"""Causal full-calendar cross-sectional targets; native engine executes deltas."""
import pandas as pd
SCORE_FIELD = 'score_blend'
DECISION_FIELD = 'decision_full_63_0'
TOP_K = 5
BUDGET = 0.8
BENCHMARK = False

class SignalEngine:
    def generate_target_panel(self,data_map):
        scores=pd.DataFrame({s:f[SCORE_FIELD] for s,f in sorted(data_map.items())})
        if BENCHMARK:
            if len(scores.columns)!=1:raise ValueError('One benchmark required')
            return pd.DataFrame(BUDGET,index=scores.index,columns=scores.columns)
        selected=scores.rank(axis=1,ascending=False,method='first').le(TOP_K)&scores.notna()
        selected &= scores.notna().sum(axis=1).ge(TOP_K).to_numpy()[:,None]
        decisions=pd.DataFrame({s:f[DECISION_FIELD] for s,f in data_map.items()}).eq(1).any(axis=1)
        return (selected.astype(float)*(BUDGET/TOP_K)).loc[decisions].reindex(scores.index).ffill().fillna(0.)

    def generate(self,data_map):
        panel=self.generate_target_panel(data_map)
        return {s:panel[s].reindex(f.index).fillna(0.) for s,f in data_map.items()}
