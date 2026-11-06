"""Source-defined combination using native SignalEngine; account owns executions."""

import pandas as pd

MODE = "COMBO"
N = 10
BUDGET = 1.0


class SignalEngine:
    def generate(self, data_map):
        if MODE == "FIXED":
            return {s: f.control_weight.astype(float) for s, f in data_map.items()}
        symbols = sorted(data_map)
        idx = pd.DatetimeIndex(sorted(set().union(*(f.index for f in data_map.values()))))
        if MODE == "INCUMBENT_HK":
            close = pd.DataFrame({s: data_map[s].total_return.reindex(idx) for s in symbols})
            score = (close.shift(21) / close.shift(252) - 1) / close.pct_change(fill_method=None).rolling(
                63, min_periods=63
            ).std()
            pool = score.notna()
        else:
            pool = pd.DataFrame({s: data_map[s].eligible.reindex(idx).eq(1) for s in symbols})
            scores = {
                k: pd.DataFrame({s: data_map[s]["score_" + k].reindex(idx) for s in symbols}).where(pool)
                for k in ["HIGH", "MOM"]
            }
            pool &= scores["HIGH"].notna() & scores["MOM"].notna()
            score = (
                (scores["HIGH"].rank(axis=1, pct=True) + scores["MOM"].rank(axis=1, pct=True)) / 2
                if MODE == "COMBO"
                else scores[MODE]
            )
        chosen = score.where(pool).rank(axis=1, ascending=False, method="first").le(N)
        chosen &= pool.sum(axis=1).ge(N).to_numpy()[:, None]
        weights = chosen.astype(float) * (BUDGET / N)
        return {s: weights[s].reindex(f.index).fillna(0) for s, f in data_map.items()}
