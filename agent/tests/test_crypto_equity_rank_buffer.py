"""Exact exit boundary, one elective swap, real holdings and prior-close quality."""

from pathlib import Path
import runpy

import pandas as pd
import pytest

HERE=Path(__file__).resolve().parents[1]/"research/crypto_equity_rank_buffer_20261110_v14"
MODULE=runpy.run_path(str(HERE/"build_signal.py"))
TARGETS=MODULE["buffered_targets"]


def scores():
    return {s:float(10-i) for i,s in enumerate("ABCDEFGHI")}


def test_holdings_exactly_at2K_do_not_churn_for_a_new_topK():
    result=TARGETS(scores(),{"D","E","F"},{},3,.8,False)
    assert set(result)=={"D","E","F"} and sum(result.values())==pytest.approx(.8)


def test_only_one_incumbent_below_exit_band_can_be_replaced():
    result=TARGETS(scores(),{"G","H","I"},{},3,.8,False)
    assert set(result)=={"A","G","H"}
    assert len({"G","H","I"}-set(result))==1


def test_ineligible_names_are_forced_out_and_fewer_slots_do_not_upsize():
    result=TARGETS({"A":1.,"B":0.,"C":float("nan")},{"B","C"},{},3,.8,False)
    assert result=={"A":.8/3}


def test_quality_applies_to_new_names_only_with_existing_stock_threshold():
    result=TARGETS({"A":1.,"B":.9,"C":.8},{"C"},{"A":24.99,"B":25.,"C":float("nan")},3,.8,True)
    assert set(result)=={"B","C"} and all(w==.8/3 for w in result.values())


def test_only_actual_funded_holdings_get_buffer_not_prior_unfilled_targets():
    result=TARGETS(scores(),set(),{},3,.8,False)
    assert set(result)=={"A","B","C"}


def test_missing_slots_can_fill_then_at_most_one_existing_outsider_replaces():
    result=TARGETS(scores(),{"H","I"},{},3,.8,False)
    assert set(result)=={"A","B","H"}


def test_tied_scores_have_deterministic_symbol_order():
    result=TARGETS(dict.fromkeys(reversed(list("ABCDEF")),1.),set(),{},3,.8,False)
    assert set(result)=={"A","B","C"}


def test_exact_generated_source_uses_timestamped_prior_session_quality():
    parent='''ENTRY_QUALITY = 'on'
import math
import pandas as pd
TOP_K = 3
BUDGET = .8
class SignalEngine:
    def generate(self,data_map):
        quality = pd.DataFrame({s:f.entry_adx14 for s,f in data_map.items()})
        self._entry_quality={s:quality[s].shift(1) for s in quality}
        return {s:f.score for s,f in data_map.items()}
    def select_rebalance_targets_at(self,scores,held,timestamp):
        return {}
    def select_rebalance_targets(self,scores,held):
        return {}
'''
    assert MODULE["build_signal"](parent,"off",.8)==parent
    for method in ["buffer","combined"]:
        namespace={}
        exec(MODULE["build_signal"](parent,method,.8),namespace)
        signal=namespace["SignalEngine"]()
        dates=pd.bdate_range("2024-01-02",periods=3)
        frames={s:pd.DataFrame({"score":v,"entry_adx14":[q,0.,0.]},index=dates)
            for s,v,q in [("A",1.,26.),("B",.8,20.),("C",.6,26.)]}
        signal.generate(frames)
        assert signal.select_rebalance_targets_at({"A":1.,"B":.8,"C":.6},set(),dates[1])=={"A":.8/3,"C":.8/3}
        assert signal.select_rebalance_targets_at({"A":1.,"B":.8,"C":.6},set(),dates[2])=={}
