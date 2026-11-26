"""Minute-close adaptation of pinned Alpaca rules; native funded positions own state.
No premarket snapshot, second bars or limit-order queue is invented.
"""
import math
import numpy as np
import pandas as pd

class SignalEngine:
    def __init__(self):
        self.features={};self.intent={};self.journal=[]
    def generate(self,data_map):
        for s,f in data_map.items():
            local=f.index.tz_localize('UTC').tz_convert('America/New_York')
            day=pd.Series(local.date,index=f.index)
            minute=pd.Series(local.hour*60+local.minute-570,index=f.index)
            x=f.copy();x['day']=day;x['minute']=minute
            # Daily previous regular close, never the current day's close.
            daily=x.groupby('day').close.last();x['previous_close']=day.map(daily.shift(1))
            x['cumulative_volume']=x.groupby('day').volume.cumsum()
            first15=x.high.where(minute<15).groupby(day).max();x['opening_high']=day.map(first15)
            for a,b in [(12,26),(40,60),(13,21)]:
                x[f'macd_{a}_{b}']=x.close.ewm(span=a,adjust=False,min_periods=a).mean()-x.close.ewm(span=b,adjust=False,min_periods=b).mean()
            x['m12_previous']=x.macd_12_26.shift(1);x['m12_previous2']=x.macd_12_26.shift(2);x['m40_previous']=x.macd_40_60.shift(1)
            self.features[s]=x
        return {s:pd.Series(0.,index=f.index) for s,f in data_map.items()}
    def select_rebalance_targets_from_state(self,scores,state,timestamp):
        targets={};equity=state['equity'];positions=state['positions'];opens=state['opens']
        local=timestamp.tz_localize('UTC').tz_convert('America/New_York')
        for s in sorted(scores):
            f=self.features[s];i=f.index.searchsorted(timestamp)-1
            if i<0:continue
            row=f.iloc[i];held=positions.get(s)
            if held:
                intent=self.intent.get(s)
                if intent is None:raise ValueError('missing entry intent for native funded position')
                exit_now=(str(row.day)!=str(local.date()) or row.minute>=374 or
                    (row.minute>=24 and (row.close<=intent['stop'] or
                    (row.close>=intent['target'] and row.macd_13_21<=0) or
                    (row.close<=held['entry_price'] and row.macd_13_21<=0))))
                if not exit_now and s in opens:
                    targets[s]=held['size']*opens[s]/equity
                elif exit_now:self.journal.append({'timestamp':timestamp.isoformat(),'symbol':s,'event':'native_position_exit_intent'})
                continue
            self.intent.pop(s,None)
            if str(row.day)!=str(local.date()) or not 15<row.minute<60 or s not in opens:continue
            if not(2<=row.close<=13 and row.previous_close>0 and row.close/row.previous_close-1>.04 and
                row.close>row.opening_high and row.cumulative_volume>30000 and
                row.macd_12_26>=0 and row.m12_previous2<row.m12_previous<row.macd_12_26 and
                row.macd_40_60>=0 and row.macd_40_60>=row.m40_previous):continue
            lows=f.low.iloc[max(0,i-99):i+1];lows=lows[lows.index.tz_localize('UTC').tz_convert('America/New_York').date==local.date()].resample('5min').min().dropna()
            diff=np.diff(lows.to_numpy());turns=np.where((diff[:-1]<=0)&(diff[1:]>0))[0]+1
            stop=float(lows.iloc[turns[-1]]-.01) if len(turns) else float(row.close*.95)
            risk=float(row.close-stop)
            if risk<=0:continue
            quantity=math.floor(state['initial_cash']*.001/risk)
            if quantity<1:continue
            weight=quantity*opens[s]/equity
            if weight<=0 or sum(abs(v) for v in targets.values())+weight>1:continue
            self.intent[s]={'stop':stop,'target':float(row.close+3*risk)};targets[s]=weight
            self.journal.append({'timestamp':timestamp.isoformat(),'symbol':s,'event':'entry_intent','shares_before_native_fitting':quantity,'stop':stop,'target':self.intent[s]['target']})
        return targets
