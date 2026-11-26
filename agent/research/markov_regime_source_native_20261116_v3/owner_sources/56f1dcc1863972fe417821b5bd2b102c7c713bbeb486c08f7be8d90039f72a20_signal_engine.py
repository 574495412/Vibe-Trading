"""Source-bound term gate with native funded holdings and monthly stock ranks."""
import pandas as pd
from src.quantlib.fomc_cycle import cycle_stock_targets
MONTHLY={}
SCHEDULE={}
class SignalEngine:
    def generate(self,data_map):
        symbols=sorted(data_map)
        raw=pd.DataFrame({s:data_map[s]['score_monthly_baseline'].where(data_map[s]['decision_monthly'].eq(1))for s in symbols})
        rank=raw.rank(axis=1,ascending=False,method='first');strength=(len(symbols)+1-rank).div(len(symbols)).fillna(0.)
        self.known_monthly={e:{s:float(strength.at[pd.Timestamp(d),s])for s in symbols}for e,(d,b)in MONTHLY.items()}
        return {s:strength[s].reindex(data_map[s].index)for s in symbols}
    def select_rebalance_targets_from_state(self,scores,state,timestamp):
        execution=timestamp.date().isoformat();decision,anchor,monthly,gross=SCHEDULE[execution]
        if decision>=execution or anchor>execution or MONTHLY[anchor][0]>=execution:raise ValueError('Known source clocks/monthly rankings required')
        return cycle_stock_targets(self.known_monthly[anchor],state,monthly=monthly,gross=gross,top_k=10,n_drop=1)
