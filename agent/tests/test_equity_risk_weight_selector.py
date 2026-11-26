"""Check clock and weighting behavior of the isolated research selector."""
import importlib.util
from pathlib import Path

import pandas as pd
import pytest


@pytest.fixture
def module():
    research=Path(__file__).resolve().parents[1]/'research/equity_risk_weights_native_20261111_v1/signal_engine.py'
    spec=importlib.util.spec_from_file_location('risk_weight_signal_fixture',research)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.TOP_K=3
    module.BUDGET=.8
    module.N_DROP=1
    module.RISK_WEIGHTED=True
    module.DECISION_BY_EXECUTION={'2025-03-03':'2025-02-28'}
    module.PRIOR_RISK={'2025-02-28':{'A':.01,'B':.02,'C':.04,'D':.08},
                       '2025-03-03':{'A':.1,'B':.001,'C':.01,'D':.003}}
    return module


def test_risk_sizing_preserves_selection_and_ignores_execution_day_inputs(module):
    selector=module.SignalEngine()
    inputs={'A':1.,'B':.9,'C':.7,'D':.5,'E':.4}
    held={'C','D','E'}
    date=pd.Timestamp('2025-03-03')
    weights=selector.select_rebalance_targets_at(inputs,held,date)
    assert set(weights)=={'A','C','D'}
    assert sum(weights.values())==pytest.approx(.8)
    assert weights['A']==pytest.approx(.8*(.5/3 + .5*100/137.5))
    module.PRIOR_RISK['2025-03-03']['A']=100.
    assert selector.select_rebalance_targets_at(inputs,held,date)==weights
    module.RISK_WEIGHTED=False
    assert selector.select_rebalance_targets_at(inputs,held,date)==dict.fromkeys(weights,.8/3)


def test_invalid_selected_risk_and_same_session_inputs_reject(module):
    inputs={'A':1.,'B':.9,'C':.7}
    timestamp=pd.Timestamp('2025-03-03')
    module.PRIOR_RISK['2025-02-28']['B']=0.
    with pytest.raises(ValueError,match='positive prior-month'):
        module.SignalEngine().select_rebalance_targets_at(inputs,set(),timestamp)
    module.DECISION_BY_EXECUTION['2025-03-03']='2025-03-03'
    with pytest.raises(ValueError,match='prior decision'):
        module.SignalEngine().select_rebalance_targets_at(inputs,set(),timestamp)
