"""Frozen System2 cash-equity adaptation;native funded unit planner."""
import pandas as pd
import exchange_calendars as xcals
from src.quantlib.turtle_system2 import TurtleSystem2Policy

class SignalEngine:
    def __init__(self):self.policy=TurtleSystem2Policy()
    def generate(self,data_map):
        dates=sorted(set().union(*(set(f.index)for f in data_map.values())))
        self.calendar=xcals.get_calendar('XNYS',start=dates[0]-pd.Timedelta(days=10),end=dates[-1]+pd.Timedelta(days=20))
        return {s:pd.Series(0.,index=f.index)for s,f in data_map.items()}
    def plan_cash_day_orders(self,bars,state,timestamp):
        next_session=self.calendar.date_to_session(timestamp+pd.Timedelta(days=1),direction='next')
        return self.policy.plan(bars,state,timestamp,next_session)
