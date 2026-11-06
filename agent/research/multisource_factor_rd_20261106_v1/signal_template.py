"""Native SignalEngine: rank paper factors on the declared issuer common mask."""

import numpy as np
import pandas as pd

MODE = "HQM"


class SignalEngine:
    def generate(self, data_map):
        if MODE == "ETF":
            return {s: pd.Series(1.0, index=df.index) for s, df in data_map.items()}
        dates = pd.DatetimeIndex(sorted(set().union(*(df.index for df in data_map.values()))))
        keys = {s: int(df["issuer_key"].iloc[0]) for s, df in data_map.items()}
        score = pd.DataFrame({s: df["paper_score"].reindex(dates).ffill() for s, df in data_map.items()})
        volatility = pd.DataFrame({s: df["risk_volatility"].reindex(dates).ffill() for s, df in data_map.items()})
        # Missing/currently ended quote series cannot retain stale eligibility
        # and contaminate another issuer's cross-sectional rank or pool size.
        eligible = pd.DataFrame({s: df["eligible"].reindex(dates).fillna(0) for s, df in data_map.items()})
        issuer_scores = score.T.groupby(keys, sort=True).mean().T
        issuer_volatility = volatility.T.groupby(keys, sort=True).mean().T
        valid = eligible.T.groupby(keys, sort=True).min().T.eq(1)
        if 0 in valid.columns:
            valid[0] = False
        pool = valid & issuer_scores.notna() & issuer_volatility.notna()
        if MODE in ("DBETA80", "BETA80"):
            highvol_rank = issuer_volatility.where(pool).rank(axis=1, ascending=False, method="first")
            pool &= highvol_rank.gt(np.ceil(pool.sum(axis=1) * 0.2), axis=0)
        if MODE == "COMMON_EQ":
            n = pool.sum(axis=1)
            gross = n.clip(upper=20) * 0.05
            weight = pool.astype(float).mul(gross.div(n.where(n > 0)).fillna(0), axis=0)
        else:
            rank = issuer_scores.where(pool).rank(axis=1, ascending=False, method="first")
            weight = rank.le(20).astype(float) * 0.05
        counts = pd.Series(keys).value_counts()
        return {s: (weight[keys[s]] / counts[keys[s]]).reindex(df.index).fillna(0) for s, df in data_map.items()}
