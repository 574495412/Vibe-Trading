"""Fixed ETF benchmark allocations; no factor fitting or return simulation."""
import pandas as pd

POLICY = 'QQQ'
ALLOCATIONS = {'QQQ': {'QQQ.US': 1.0}, 'MTUM': {'MTUM.US': 1.0}, 'QUAL_MTUM': {'QUAL.US': .5, 'MTUM.US': .5}}


class SignalEngine:
    def generate_target_panel(self, data_map):
        symbols = sorted(data_map)
        reference = next(iter(data_map.values())).index
        decisions = pd.DataFrame({s: f['decision_monthly'] for s, f in data_map.items()}).eq(1).any(axis=1)
        targets = pd.DataFrame(0., index=reference, columns=symbols)
        for symbol, weight in ALLOCATIONS[POLICY].items():
            targets[symbol] = weight
        return targets.loc[decisions].reindex(reference).ffill().fillna(0.)

    def generate(self, data_map):
        targets = self.generate_target_panel(data_map)
        return {s: targets[s].reindex(f.index).fillna(0.) for s, f in data_map.items()}
