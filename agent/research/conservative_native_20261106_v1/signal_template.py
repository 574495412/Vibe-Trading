"""Conservative Formula selections; native account owns fills and settlement."""
import numpy as np
import pandas as pd

MODE = "CF100"


class SignalEngine:
    def generate(self, data_map):
        if MODE == 'FIXED':
            return {s: frame['control_weight'].astype(float) for s, frame in data_map.items()}
        dates = pd.DatetimeIndex(sorted(set().union(*(f.index for f in data_map.values()))))
        keys = {s: int(f['issuer_key'].iloc[0]) for s, f in data_map.items()}
        frames = {name: pd.DataFrame({s: f[name].reindex(dates).ffill() for s, f in data_map.items()}).T.groupby(keys, sort=True).mean().T
                  for name in ['score_LOWVOL', 'score_MOM', 'score_NPY']}
        eligible = pd.DataFrame({s: f['eligible'].reindex(dates).fillna(0) for s, f in data_map.items()})
        pool = eligible.T.groupby(keys, sort=True).min().T.eq(1)
        for frame in frames.values():
            pool &= frame.notna()
        if 0 in pool.columns:
            pool[0] = False
        count = pool.sum(axis=1)
        n = np.ceil(count * .1)
        if MODE in {'CF100', 'CF10P'}:
            low = frames['score_LOWVOL'].where(pool).rank(axis=1, ascending=False, method='first')
            half = pool & low.le(np.ceil(count / 2), axis=0)
            # Source ranks are recomputed inside the low-volatility half.
            score = -(frames['score_MOM'].where(half).rank(axis=1, ascending=False, method='average')
                      + frames['score_NPY'].where(half).rank(axis=1, ascending=False, method='average')) / 2
            rank = score.rank(axis=1, ascending=False, method='first')
            chosen = rank.le(100) & half.sum(axis=1).ge(100).to_numpy()[:, None] if MODE == 'CF100' else rank.le(n, axis=0)
        elif MODE == 'COMMON_EQ':
            chosen = pool
        else:
            score = frames['score_' + MODE.removesuffix('10P')].where(pool)
            chosen = score.rank(axis=1, ascending=False, method='first').le(n, axis=0)
        weights = chosen.astype(float).div(chosen.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)
        return {s: weights[keys[s]].reindex(f.index).fillna(0) for s, f in data_map.items()}
