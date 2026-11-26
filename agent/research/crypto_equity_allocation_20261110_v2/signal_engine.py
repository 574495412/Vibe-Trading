"""Monthly allocation adaptations; native engine owns cash, lots and every fill."""

import numpy as np
import pandas as pd

POLICY = "core"
MARKET = "US"


class SignalEngine:
    def generate_target_panel(self, data_map):
        symbols = sorted(data_map)
        index = pd.DatetimeIndex(sorted(set().union(*(set(f.index) for f in data_map.values()))))
        if not all(frame.index.equals(index) for frame in data_map.values()):
            raise ValueError("Require a complete common session panel")
        result = pd.DataFrame(np.nan, index=index, columns=symbols)
        members = [s for s in symbols if data_map[s].core_member.iloc[0] == 1]
        budget = 1.0 if MARKET == "US" else 0.8
        for day in index:
            if data_map[symbols[0]].at[day, "active"] != 1:
                result.loc[day] = 0.0
                continue
            if data_map[symbols[0]].at[day, "month_end"] != 1:
                continue
            if POLICY in {"benchmark", "equal"}:
                result.loc[day] = {s: data_map[s].at[day, "allocation_weight"] for s in symbols}
                continue
            scores = {s: data_map[s].at[day, "riskadj_score"] for s in members}
            if not all(np.isfinite(value) for value in scores.values()):
                raise ValueError("Incomplete active core factor coverage")
            ranked = sorted(members, key=lambda s: (-scores[s], s))
            count = (1 if MARKET == "US" else 2) if POLICY == "slots" else (2 if MARKET == "US" else 3)
            chosen = ranked[:count]
            weights = dict.fromkeys(chosen, budget / count)
            if POLICY == "strength":
                for symbol in chosen:
                    strength = data_map[symbol].at[day, "relative_strength"]
                    if not np.isfinite(strength):
                        raise ValueError("Missing relative-strength allocation input")
                    weights[symbol] *= 1.75 if strength >= 0.05 else (0.65 if strength < 0 else 1.0)
                scale = budget / sum(weights.values())
                weights = {s: weight * scale for s, weight in weights.items()}
            elif POLICY not in {"core", "slots"}:
                raise ValueError("Unknown allocation policy")
            result.loc[day] = 0.0
            result.loc[day, list(weights)] = list(weights.values())
        return result.ffill().fillna(0.0)

    def generate(self, data_map):
        targets = self.generate_target_panel(data_map)
        return {s: targets[s].reindex(frame.index) for s, frame in data_map.items()}
