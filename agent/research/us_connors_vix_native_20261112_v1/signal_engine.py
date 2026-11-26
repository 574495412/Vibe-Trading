"""Native Registry signals and actual-funded-state source rules."""
import pandas as pd
from src.factors.registry import Registry
from src.quantlib.connors_allocation import connors_weights

POLICY = 'baseline'
EXPOSURE_BY_EXECUTION = {}
DAILY_BY_EXECUTION = {}
SOURCE_SYMBOLS = []


class SignalEngine:
    def generate(self,data_map):
        self.data=data_map
        if POLICY in {'baseline','full'}:
            scores=pd.DataFrame({s:f.score_monthly_baseline.where(f.decision_monthly.eq(1)) for s,f in data_map.items()})
            ranks=scores.rank(axis=1,ascending=False,method='first')
            values=(len(data_map)+1-ranks)/len(data_map)
        else:
            close=pd.DataFrame({s:f.close for s,f in data_map.items()})
            panel=dict(close=close,source_rsi2=pd.DataFrame({s:f.connors_rsi2 for s,f in data_map.items()}),source_previous_rsi2=pd.DataFrame({s:f.connors_previous_rsi2 for s,f in data_map.items()}))
            name='core_source_cum_ema_rsi2_reversion' if POLICY=='cumulative_rsi' else 'core_source_ema_rsi2_reversion'
            values=Registry().compute(name,panel)/(200 if POLICY=='cumulative_rsi' else 100)
        return {s:values[s].reindex(f.index).fillna(0.) for s,f in data_map.items()}

    def select_rebalance_targets_from_state(self,scores,state,timestamp):
        execution=str(timestamp.date())
        if POLICY in {'baseline','full'}:
            ordered=sorted((s for s,v in scores.items() if v>0),key=lambda s:(-scores[s],s))
            if len(ordered)<10:return {}
            held={s for s,p in state['positions'].items() if p['size']>1e-9}
            incumbents=[s for s in ordered if s in held][:10]
            protected=set(incumbents[:max(0,len(incumbents)-1)])
            additions=[s for s in ordered if s not in protected][:10-len(protected)]
            decision,budget=EXPOSURE_BY_EXECUTION[execution]
            if decision>=execution:raise ValueError('Earlier original decision required')
            return dict.fromkeys(sorted(protected.union(additions)),budget/10)
        decision=DAILY_BY_EXECUTION[execution]
        if decision>=execution:raise ValueError('Prior completed feature day required')
        clock=(pd.Timestamp(decision)+pd.Timedelta(hours=17,minutes=15)).tz_localize('America/New_York').tz_convert('UTC')
        opening=(timestamp+pd.Timedelta(hours=9,minutes=30)).tz_localize('America/New_York').tz_convert('UTC')
        if clock>=opening:raise ValueError('Modeled macro availability must precede native open')
        features={}
        for symbol in SOURCE_SYMBOLS:
            frame=self.data[symbol]
            if pd.Timestamp(decision) not in frame.index:
                features[symbol]=dict(rsi2=float('nan'),previous_rsi2=float('nan'),entry_eligible=False,above_ma200=False)
                continue
            row=frame.loc[decision]
            features[symbol]=dict(rsi2=float(row.connors_rsi2),previous_rsi2=float(row.connors_previous_rsi2),entry_eligible=bool(row.connors_entry_eligible) if pd.notna(row.connors_entry_eligible) else False,above_ma200=bool(row.connors_above_ma200) if pd.notna(row.connors_above_ma200) else False,vix_rsi2=float(row.connors_vix_rsi2),vix_open=float(row.connors_vix_open),vix_previous_close=float(row.connors_vix_previous_close))
        return connors_weights(features,state,policy=POLICY,execution=execution)
