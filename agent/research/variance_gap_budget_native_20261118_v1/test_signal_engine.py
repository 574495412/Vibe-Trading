"""Funded membership parity, missing-budget guard and no new price access."""
import copy, importlib.util, json, math
from pathlib import Path
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent


def module():
    spec = importlib.util.spec_from_file_location('variance_gap_signal_test', HERE/'signal_engine.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def unchanged_reference():
    protocol = json.loads((HERE/'protocol.json').read_text())
    path = Path(protocol['baseline_runs']['standard'])/'code/signal_engine.py'
    spec = importlib.util.spec_from_file_location('unchanged_native_monthly_reference', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize('budget', [1., .5])
@pytest.mark.parametrize('positions', [{}, {'S00':{'size':1.},'S11':{'size':2.}},
    {f'S{i:02d}':{'size':float(i+1)} for i in range(10)}])
def test_funded_membership_matches_unchanged_top10_drop1(budget, positions):
    mod = module()
    mod.EXPOSURE_BY_EXECUTION = {'2023-04-03':('2023-03-31',budget)}
    scores = {f'S{i:02d}':float(20-i) for i in range(20)}
    state = {'positions':copy.deepcopy(positions), 'equity':10000., 'available_cash':1000., 'opens':{}}
    before = copy.deepcopy(state)
    actual = mod.SignalEngine().select_rebalance_targets_from_state(scores,state,pd.Timestamp('2023-04-03'))
    original = unchanged_reference()
    original.EXPOSURE_BY_EXECUTION = {'2023-04-03':('2023-03-31',budget)}
    expected = original.SignalEngine().select_rebalance_targets_at(
        scores, frozenset(positions), pd.Timestamp('2023-04-03'))
    assert actual == expected
    assert state == before


@pytest.mark.parametrize('decision,budget', [('2023-04-03',1.), ('2023-03-31',math.nan),
    ('2023-03-31',0.), ('2023-03-31',1.01)])
def test_unknown_or_unavailable_budget_never_falls_to_half(decision,budget):
    mod = module()
    mod.EXPOSURE_BY_EXECUTION = {'2023-04-03':(decision,budget)}
    with pytest.raises(ValueError):
        mod.SignalEngine().select_rebalance_targets_from_state(
            {f'S{i}':float(i+1) for i in range(10)}, {'positions':{}}, pd.Timestamp('2023-04-03'))


def test_unqualified_stocks_and_zero_positions_are_not_incumbents():
    mod = module()
    mod.EXPOSURE_BY_EXECUTION = {'2023-04-03':('2023-03-31',.5)}
    scores = {f'S{i:02d}':float(i+1) for i in range(12)}
    scores['UNQUALIFIED'] = 0.
    positions = {'UNQUALIFIED':{'size':99.}, 'S00':{'size':0.}}
    actual = mod.SignalEngine().select_rebalance_targets_from_state(scores, {'positions':positions},
                                                                            pd.Timestamp('2023-04-03'))
    assert 'UNQUALIFIED' not in actual and 'S00' not in actual
    assert len(actual) == 10 and sum(actual.values()) == pytest.approx(.5)
