"""Fixed monthly factor combinations through native complete target panels."""

import numpy as np
import pandas as pd

POLICY = "core"
MARKET = "US"


class SignalEngine:
    def generate_target_panel(self, data_map):
        symbols = sorted(data_map)
        index = pd.DatetimeIndex(sorted(set().union(*(set(f.index) for f in data_map.values()))))
        if not all(f.index.equals(index) for f in data_map.values()):
            raise ValueError("Require the complete supplied venue session grid")
        members = [s for s in symbols if data_map[s].pool_member.iloc[0] == 1]
        features = {
            name: pd.DataFrame({s: data_map[s][name] for s in members})
            for name in ["riskadj_score", "max7_score", "salience_score"]
        }
        common = features["riskadj_score"].notna()
        for f in features.values():
            common &= f.notna()
        ranks = {name: frame.where(common).rank(axis=1, pct=True) for name, frame in features.items()}
        if POLICY == "maxblend":
            scores = (ranks["riskadj_score"] + ranks["max7_score"]) / 2
        elif POLICY == "salienceblend":
            scores = (ranks["riskadj_score"] + ranks["salience_score"]) / 2
        else:
            scores = features["riskadj_score"].where(common)
        result = pd.DataFrame(np.nan, index=index, columns=symbols)
        for day in index:
            row = data_map[symbols[0]].loc[day]
            if row.active != 1:
                result.loc[day] = 0.0
                continue
            if row.month_end != 1:
                continue
            result.loc[day] = 0.0
            if POLICY in {"benchmark", "aggressive", "equal"} or (POLICY == "core" and MARKET == "US"):
                result.loc[day] = {s: data_map[s].at[day, "allocation_weight"] for s in symbols}
                continue
            values = scores.loc[day].round(12)
            chosen = sorted(values.index[values.notna()], key=lambda s: (-values[s], s))
            n = 2 if MARKET == "US" else 3
            if len(chosen) < n:
                continue
            chosen = chosen[:n]
            result.loc[day, chosen] = (1.0 if MARKET == "US" else 0.8) / n
        return result.ffill().fillna(0.0)

    def generate(self, data_map):
        targets = self.generate_target_panel(data_map)
        return {s: targets[s].reindex(f.index) for s, f in data_map.items()}
