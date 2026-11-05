"""Offline speed adapter, retaining frozen native transaction and fill equations.

Suppress ignored intermediate snapshot serialization; never change economic
state, transactional deep copies, or the engine files used by paper observers.
The planner receives exactly the unprocessed calendar rows it would visit.
"""
from types import FunctionType
import pandas as pd

from ..us_factor_promotion_20261104 import historical_execution as h
from ..us_factor_promotion_20261104.historical_merger_ledger import MergerLedger


class ReplayLedger(MergerLedger):
    def snapshot(self):
        if getattr(self,'_skip_intermediate_snapshot',False): return None
        return super().snapshot()

    def apply(self,event):
        self._skip_intermediate_snapshot=True
        try:
            super().apply(event)
        finally:
            self._skip_intermediate_snapshot=False
        # Offline callers inspect the final snapshot explicitly.


def build_plan(ledger,bundle,account,now):
    original=h.planner.build_plan
    initial=str(pd.Timestamp(ledger.policy['created_at']).date())
    final=str((pd.Timestamp(bundle['day'])+pd.Timedelta(days=1)).date())
    def schedule(market,start,end):
        cal=h.schedule(market,start,end)
        if start==initial and end==final:
            return cal.loc[cal['close']>pd.Timestamp(ledger.last_financial_at)]
        return cal
    namespace=original.__globals__.copy()
    namespace.update(schedule=schedule,settlement=h.settlement)
    planner=FunctionType(original.__code__,namespace,original.__name__,original.__defaults__)
    planner.__kwdefaults__=original.__kwdefaults__.copy()
    return planner(ledger,bundle,account,now,allow_targets=False)
