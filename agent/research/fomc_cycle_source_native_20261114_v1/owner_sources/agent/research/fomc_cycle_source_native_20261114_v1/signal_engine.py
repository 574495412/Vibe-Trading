"""Original monthly ranking plus native funded phase-resize interfaces."""
import pandas as pd
from src.quantlib.fomc_cycle import cycle_stock_targets

POLICY='cycle_blend'
MONTHLY={}
SCHEDULE={}

class SignalEngine:
    def generate(self,data_map):
        symbols=sorted(data_map)
        raw=pd.DataFrame({s:data_map[s]['score_monthly_baseline'].where(data_map[s]['decision_monthly'].eq(1))for s in symbols})
        rank=raw.rank(axis=1,ascending=False,method='first')
        strength=(len(symbols)+1-rank).div(len(symbols)).fillna(0.)
        self.known_monthly={execution:{s:float(strength.at[pd.Timestamp(decision),s])for s in symbols}
                            for execution,(decision,budget)in MONTHLY.items()}
        return {s:strength[s].reindex(data_map[s].index)for s in symbols}

    def select_rebalance_targets_from_state(self,scores,state,timestamp):
        execution=timestamp.date().isoformat();row=SCHEDULE[execution]
        decision,monthly_execution,monthly,gross=row
        if decision>=execution or monthly_execution>execution or MONTHLY[monthly_execution][0]>=execution:
            raise ValueError('Known prior-close schedule/ranking required')
        known=self.known_monthly[monthly_execution]
        return cycle_stock_targets(known,state,monthly=monthly,gross=gross,top_k=10,n_drop=1)
