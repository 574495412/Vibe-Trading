"""Supported native strategy interface: baseline control or source full rules."""
import math
import pandas as pd
from src.quantlib.systematic_momentum import buffered_momentum_targets

POLICY = 'source'
SOURCE_SCHEDULE = {}
EXPOSURE_BY_EXECUTION = {}


class SignalEngine:
    def generate(self,data_map):
        symbols=sorted(data_map)
        if POLICY=='baseline':
            raw=pd.DataFrame({s:data_map[s]['score_monthly_baseline'].where(data_map[s]['decision_monthly'].eq(1)) for s in symbols})
            rank=raw.rank(axis=1,ascending=False,method='first')
            strength=(len(symbols)+1-rank).div(len(symbols)).fillna(0.)
        else:
            raw=pd.DataFrame({s:data_map[s]['score_monthly_systematic'].where(data_map[s]['decision_systematic'].eq(1)) for s in symbols})
            strength=raw.rank(axis=1,ascending=True,method='min').div(raw.notna().sum(axis=1),axis=0).fillna(0.)
            self.decision_scores={}
            for execution,(decision,regime) in SOURCE_SCHEDULE.items():
                stamp=pd.Timestamp(decision)
                self.decision_scores[execution]={s:float(raw.at[stamp,s]) for s in symbols
                                                 if stamp in raw.index and pd.notna(raw.at[stamp,s])}
        return {s:strength[s].reindex(data_map[s].index) for s in symbols}

    def select_rebalance_targets_from_state(self,scores,state,timestamp):
        execution=timestamp.date().isoformat()
        if POLICY=='baseline':
            ordered=sorted((s for s,v in scores.items() if v>0),key=lambda s:(-scores[s],s))
            if len(ordered)<10:return {}
            held=state['positions']
            incumbents=[s for s in ordered if s in held][:10]
            protected=set(incumbents[:max(0,len(incumbents)-1)])
            additions=[s for s in ordered if s not in protected][:10-len(protected)]
            decision,multiplier=EXPOSURE_BY_EXECUTION[execution]
            if decision>=execution or not math.isfinite(multiplier) or not .5<=multiplier<=1.:
                raise ValueError('Earlier completed baseline budget observation required')
            return dict.fromkeys(sorted(protected.union(additions)),multiplier/10)
        decision,regime=SOURCE_SCHEDULE[execution]
        if decision>=execution:raise ValueError('Prior completed source close required')
        values={s:v for s,v in self.decision_scores[execution].items() if s in scores}
        return buffered_momentum_targets(values,state,regime_ok=regime)
