"""Native supported state-selector strategy;no shadow holdings or account NAV."""
import math
import pandas as pd
from src.quantlib.clenow_allocation import weekly_clenow_weights
POLICY = 'baseline'
EXPOSURE_BY_EXECUTION = {}
WEEKLY_BY_EXECUTION = {}
SOURCE_SYMBOLS = []

class SignalEngine:
    def generate(self,data_map):
        self.data=data_map;symbols=sorted(data_map)
        if POLICY in {'baseline','full_control'}:
            field='score_monthly_baseline';decision='decision_monthly'
        else:field='score_weekly_source';decision='decision_weekly'
        score=pd.DataFrame({s:data_map[s][field].where(data_map[s][decision].eq(1)) for s in symbols})
        rank=score.rank(axis=1,ascending=False,method='first');strength=(len(symbols)+1-rank).div(len(symbols)).fillna(0.)
        return {s:strength[s].reindex(data_map[s].index) for s in symbols}

    def select_rebalance_targets_from_state(self,scores,state,timestamp):
        execution=str(timestamp.date())
        if POLICY in {'baseline','full_control'}:
            ordered=sorted((s for s,v in scores.items() if v>0),key=lambda s:(-scores[s],s))
            if len(ordered)<10:return {}
            held={s for s,p in state['positions'].items() if p['size']>1e-9};incumbents=[s for s in ordered if s in held][:10];protected=set(incumbents[:max(0,len(incumbents)-1)]);additions=[s for s in ordered if s not in protected][:10-len(protected)]
            decision,multiplier=EXPOSURE_BY_EXECUTION[execution]
            if decision>=execution or not .5<=multiplier<=1:raise ValueError('Earlier valid original exposure required')
            return dict.fromkeys(sorted(protected.union(additions)),multiplier/10)
        decision=WEEKLY_BY_EXECUTION[execution]
        if decision>=execution:raise ValueError('Source indicators must precede native execution open')
        # Native alignment shifts on each symbol's own quote calendar and may
        # carry a last signal after a halt/delisting. This complete-calendar
        # source contract instead requires its exact completed decision row.
        ranking=dict.fromkeys(SOURCE_SYMBOLS,float('nan'));features={};market=[]
        for s in SOURCE_SYMBOLS:
            if pd.Timestamp(decision) not in self.data[s].index:
                continue
            row=self.data[s].loc[decision];ranking[s]=float(row['score_weekly_source']);trend=row['above_ma100_weekly'];features[s]=dict(feature_close=float(row['feature_close_weekly']),atr20=float(row['atr20_weekly']),above_ma100=bool(trend) if pd.notna(trend) else False,max_abs_move90=float(row['max_move90_weekly']))
            if pd.notna(row['market_entry_weekly']):market.append(bool(row['market_entry_weekly']))
        if not market or len(set(market))!=1:raise ValueError('One known common market gate required')
        gate=True if POLICY=='weekly_no_gate' else market[0]
        return weekly_clenow_weights(ranking,features,state,entry_allowed=gate)
