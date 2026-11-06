"""Source-adapted SUE ranking on dated features; native engine owns execution lag."""
import numpy as np
import pandas as pd

MODE = "SUE"


class SignalEngine:
    def generate(self, data_map):
        if MODE == "FIXED":
            return {s: frame["control_weight"].astype(float) for s, frame in data_map.items()}
        dates = pd.DatetimeIndex(sorted(set().union(*(f.index for f in data_map.values()))))
        keys = {s: int(f["issuer_key"].iloc[0]) for s, f in data_map.items()}
        score_name = "score_M12_COMMON" if MODE == "M12_COMMON" else "score_SUE"
        score = pd.DataFrame({s: f[score_name].reindex(dates).ffill() for s, f in data_map.items()})
        eligible = pd.DataFrame({s: f["eligible"].reindex(dates).fillna(0) for s, f in data_map.items()})
        score = score.T.groupby(keys, sort=True).mean().T
        pool = eligible.T.groupby(keys, sort=True).min().T.eq(1) & score.notna()
        if 0 in pool.columns:
            pool[0] = False
        count = pool.sum(axis=1)
        if MODE == "COMMON_EQ":
            chosen = pool
            selected_n = count
        else:
            n = np.ceil(count * .05)
            rank = score.where(pool).rank(axis=1, ascending=False, method="first")
            chosen = rank.le(n, axis=0)
            selected_n = chosen.sum(axis=1)
        weight = chosen.astype(float).div(selected_n.where(selected_n > 0), axis=0).fillna(0)
        classes = pd.Series(keys).value_counts()
        return {s: (weight[keys[s]] / classes[keys[s]]).reindex(f.index).fillna(0) for s, f in data_map.items()}
