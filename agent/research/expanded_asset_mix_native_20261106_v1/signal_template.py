"""ETF subset controls for the expanded pool; native next-open cash execution."""
import pandas as pd
from src.quantlib.multi_asset_strategies import monthly_trend
MODE = 'EQ3'
N = 10
BUDGET = 1.0
class SignalEngine:
    def generate(self, data_map):
        idx=max(data_map.values(),key=len).index
        months=idx[max(data_map.values(),key=len).month_end.eq(1)]
        decisions=idx[max(data_map.values(),key=len).allocation_decision.eq(1)]
        assets={int(f.asset_role.iloc[0]):s for s,f in data_map.items()}
        gates={s:monthly_trend(f.tri,months).reindex(idx).ffill().fillna(0) for s,f in data_map.items()}
        frame=pd.DataFrame(0.,index=idx,columns=sorted(data_map))
        if MODE=='EQ3':frame[:]=1/3
        elif MODE=='TREND3':
            for s in frame:frame[s]=gates[s]/3
        elif MODE=='SWITCH3':
            eq=assets[1];frame[eq]=gates[eq]
            for role in [2,3]:frame[assets[role]]=(1-gates[eq])*gates[assets[role]]/2
        else:raise ValueError(MODE)
        frame=frame.reindex(decisions).reindex(idx).ffill().fillna(0)
        return {s:frame[s].reindex(f.index).fillna(0) for s,f in data_map.items()}
