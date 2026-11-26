"""Cross-sectional target panel; native engine owns account execution."""
import pandas as pd

SCORE_FIELD = "score_21_acceleration"
DECISION_FIELD = "decision_21"
TOP_K = 5
BUDGET = 0.8
BENCHMARK = False


class SignalEngine:
    def generate_target_panel(self, data_map):
        symbols = sorted(data_map)
        scores = pd.DataFrame({s:f[SCORE_FIELD] for s,f in sorted(data_map.items())})
        if BENCHMARK:
            if len(symbols) != 1: raise ValueError("Benchmark requires one loaded instrument")
            return scores * 0.0 + BUDGET if scores.notna().all().all() else pd.DataFrame(BUDGET,index=scores.index,columns=symbols)
        valid = scores.notna().sum(axis=1).ge(TOP_K)
        selected = scores.rank(axis=1,ascending=False,method="first").le(TOP_K) & scores.notna()
        selected &= valid.to_numpy()[:,None]
        decisions = pd.DataFrame({s:f[DECISION_FIELD] for s,f in data_map.items()}).eq(1).any(axis=1)
        targets = (selected.astype(float) * (BUDGET/TOP_K)).loc[decisions].reindex(scores.index).ffill().fillna(0.)
        return targets

    def generate(self, data_map):
        panel = self.generate_target_panel(data_map)
        return {s:panel[s].reindex(f.index).fillna(0.) for s,f in data_map.items()}
