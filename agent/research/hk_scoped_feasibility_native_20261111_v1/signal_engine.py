"""Stock multifactor and gold sleeves executed within one native cash book."""
from pathlib import Path
import json
import pandas as pd

TOP_K = 3
BUDGET = 0.8
POLICY = 'stock'
N_DROP = 1


class SignalEngine:
    def __init__(self):
        self.plan=json.loads(Path(__file__).with_name('portfolio_plan.json').read_text())

    def generate(self,data_map):
        panel=pd.read_csv(Path(__file__).with_name('score_panel.csv'),index_col=0,parse_dates=True,float_precision='round_trip')
        symbols=sorted(data_map)
        scores=pd.DataFrame({s:panel[s].reindex(data_map[s].index) if s in panel else pd.Series(float('nan'),index=data_map[s].index) for s in symbols})
        rank=scores.rank(axis=1,ascending=False,method='first')
        strength=(len(symbols)+1-rank).div(len(symbols)).fillna(0.)
        return {s:strength[s].reindex(data_map[s].index) for s in symbols}

    def select_rebalance_targets_at(self,scores,held,timestamp):
        day=timestamp.date().isoformat()
        if day in self.plan['exit_executions']:return {}
        if POLICY=='benchmark':return {'2800.HK':1.}
        gold_gate=self.plan['gold_gate_by_execution'][day]
        if POLICY in ['gold','gold_trend']:
            return {'2840.HK':BUDGET} if POLICY=='gold' or gold_gate else {}
        ordered=sorted((s for s,v in scores.items() if v>0 and s in self.plan['stock_members']),key=lambda s:(-scores[s],s))
        targets={}
        if len(ordered)>=TOP_K:
            incumbents=[s for s in ordered if s in held][:TOP_K]
            protected=set(incumbents[:max(0,len(incumbents)-N_DROP)])
            additions=[s for s in ordered if s not in protected][:TOP_K-len(protected)]
            budget=BUDGET if POLICY=='stock' else BUDGET/2
            targets=dict.fromkeys(sorted(protected.union(additions)),budget/TOP_K)
        if POLICY=='mix' or POLICY=='mix_trend' and gold_gate:targets['2840.HK']=BUDGET/2
        return targets
