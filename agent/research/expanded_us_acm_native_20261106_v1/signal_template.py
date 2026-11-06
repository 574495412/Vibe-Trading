"""Twelve-calendar-month ETF rotation with admitted complete warmup."""
from src.quantlib.multi_asset_strategies import asset_momentum
import pandas as pd
MODE = 'ACM'
N = 10
BUDGET = 1.0
class SignalEngine:
    def generate(self,data_map):
        anchor=max(data_map.values(),key=len);idx=anchor.index
        months=idx[anchor.month_end.eq(1)];decisions=idx[anchor.allocation_decision.eq(1)]
        prices=pd.DataFrame({s:f.tri for s,f in data_map.items()})
        before=months[months<=decisions[0]]
        if len(before)<13 or prices.reindex(before[-13:]).isna().any().any():
            raise ValueError('INSUFFICIENT_12_MONTH_ROTATION_WARMUP')
        weights=asset_momentum(prices,months).reindex(decisions).reindex(idx).ffill().fillna(0)
        return {s:weights[s]for s in data_map}
