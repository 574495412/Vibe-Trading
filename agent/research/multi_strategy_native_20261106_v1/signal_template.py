"""Allocate shadow strategies; native broker model executes net stock targets."""

import pandas as pd
from src.quantlib.strategy_allocation import allocate_strategies

MODE = "EQ"


class SignalEngine:
    def generate(self, data_map):
        anchor = max(data_map.values(), key=len)
        index = anchor.index
        union = pd.DatetimeIndex(sorted(set().union(*(f.index for f in data_map.values()))))
        if not index.equals(union):
            raise ValueError("Complete reference calendar required")
        if MODE.startswith("SLEEVE_"):
            k = int(MODE[-1])
            return {s: f[f"sleeve_{k}"].astype(float) for s, f in data_map.items()}
        nav = pd.DataFrame({f"S{k}": anchor[f"nav_{k}"] for k in range(3)})
        dates = index[anchor.allocation_decision.eq(1)]
        weights = allocate_strategies(nav, dates, MODE, top_n=2).reindex(index).ffill().fillna(0)
        return {
            s: sum(weights[f"S{k}"].reindex(f.index) * f[f"sleeve_{k}"] for k in range(3)) for s, f in data_map.items()
        }
