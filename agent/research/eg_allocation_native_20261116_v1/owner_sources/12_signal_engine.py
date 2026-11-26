"""Original fundedTop10/drop1 and budget with native mature multiplicative EG."""
import math
import pandas as pd
from backtest.loaders.hrp_inputs import load_hrp_history
from backtest.loaders.online_allocation_inputs import monthly_price_relative_window,funded_reference_weights
from src.quantlib.online_allocation import exponentiated_gradient

POLICY = 'baseline'
EXPOSURE_BY_EXECUTION = {}
RISK_PRICE_PATH = ''
RISK_PRICE_SHA256 = ''
RISK_EVENT_PATH = ''
RISK_EVENT_SHA256 = ''


class SignalEngine:
    def generate(self,data_map):
        symbols=sorted(data_map)
        raw=pd.DataFrame({s:data_map[s]['score_monthly_baseline'].where(data_map[s]['decision_monthly'].eq(1))for s in symbols})
        ranks=raw.rank(axis=1,ascending=False,method='first')
        strength=(len(symbols)+1-ranks).div(len(symbols)).fillna(0.)
        if POLICY=='eg':
            self.risk_price,self.risk_events=load_hrp_history(RISK_PRICE_PATH,RISK_PRICE_SHA256,RISK_EVENT_PATH,RISK_EVENT_SHA256)
        return {s:strength[s].reindex(data_map[s].index)for s in symbols}

    def select_rebalance_targets_from_state(self,scores,state,timestamp):
        ordered=sorted((s for s,v in scores.items()if v>0),key=lambda s:(-scores[s],s))
        if len(ordered)<10:return {}
        incumbents=[s for s in ordered if s in state['positions']][:10]
        protected=set(incumbents[:max(0,len(incumbents)-1)])
        additions=[s for s in ordered if s not in protected][:10-len(protected)]
        selected=sorted(protected.union(additions));execution=timestamp.date().isoformat()
        decision,budget=EXPOSURE_BY_EXECUTION[execution]
        if decision>=execution or not math.isfinite(budget)or not .5<=budget<=1.:
            raise ValueError('Original completed-close budget required')
        if POLICY=='baseline':return dict.fromkeys(selected,budget/10.)
        if POLICY!='eg':raise ValueError('Unknown allocation policy')
        prices=monthly_price_relative_window(self.risk_price,self.risk_events,selected,as_of=decision)
        reference=funded_reference_weights(selected,state['positions'],state['opens'])
        weights,_=exponentiated_gradient(prices.iloc[-1]/prices.iloc[0],reference,eta=.05)
        return {s:float(weights[s])*budget for s in selected}
