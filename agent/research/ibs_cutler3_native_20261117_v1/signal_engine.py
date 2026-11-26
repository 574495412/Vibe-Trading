"""Frozen source-indicator requests through native CashDayOrders."""
import pandas as pd
from src.quantlib.ibs_cutler_policy import IBSCutlerPolicy
POLICY = 'ibs_filtered'
class SignalEngine:
 def __init__(self):self.policy=IBSCutlerPolicy(policy=POLICY)
 def generate(self,data_map):return {s:pd.Series(0.,index=f.index) for s,f in data_map.items()}
 def plan_cash_day_orders(self,bars,state,timestamp):return self.policy.plan(bars,state,timestamp)
