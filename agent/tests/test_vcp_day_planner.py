import importlib.util
from pathlib import Path
import pandas as pd
import pytest


def engine():
    path=Path(__file__).resolve().parents[1]/'research/vcp_source_native_20261113_v1/vcp_signal_engine.py'
    spec=importlib.util.spec_from_file_location('vcp_native_planner',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.SignalEngine()


def bar(**extra):
    return dict(close=99.,high=100.,vcp_known=1.,vcp_setup=1.,vcp_regime=1.,vcp_pivot=105.,
                vcp_stop=90.,vcp_tight=.05,vcp_dry=.6,vcp_unit_scale=1.,vcp_rs=.2,
                vcp_volume=100.,vcp_avgvol=100.,vcp_ma200=80.,**extra)


def state(positions=None):return dict(positions=positions or {},equity=10000.,available_cash=10000.,bootstrap=False)


def test_prior_setup_high_touch_confirmed_with_final_volume_not_close_breakout():
    e=engine();assert not e.plan_cash_day_orders({'A':bar()},state(),pd.Timestamp('2023-03-31'))
    b=dict(bar(),high=106.,close=100.,vcp_volume=160.,vcp_setup=0.)
    orders=e.plan_cash_day_orders({'A':b},state(),pd.Timestamp('2023-04-03'))
    assert len(orders)==1 and orders[0]['kind']=='buy_open'
    order=orders[0]
    assert order['protective_stop']==90. and order['risk_budget']==75. and order['cash_budget']==2500.
    assert order['metadata']['setup_decision']=='2023-03-31'
    assert order['metadata']['confirmation_decision']=='2023-04-03'


@pytest.mark.parametrize('age',[9,10,11])
def test_source_expiry_includes_tenth_confirmation_bar_only(age):
    e=engine();e.plan_cash_day_orders({'A':bar()},state(),pd.Timestamp('2023-03-31'))
    for i in range(1,age):e.plan_cash_day_orders({'A':dict(bar(),vcp_setup=0.)},state(),pd.Timestamp('2023-04-01')+pd.Timedelta(days=i))
    result=e.plan_cash_day_orders({'A':dict(bar(),vcp_setup=0.,high=106.,vcp_volume=160.)},state(),pd.Timestamp('2023-04-01')+pd.Timedelta(days=age))
    assert bool(result)==(age<=10)


def test_unheld_pending_uses_current_known_split_conversion():
    e=engine();e.plan_cash_day_orders({'A':bar()},state(),pd.Timestamp('2023-03-31'))
    b=dict(bar(),vcp_unit_scale=2.,high=53.,close=50.,vcp_volume=160.,vcp_setup=0.)
    order=e.plan_cash_day_orders({'A':b},state(),pd.Timestamp('2023-04-03'))[0]
    assert order['protective_stop']==45. and order['metadata']['pivot']==52.5


def test_unknown_input_invalidates_pending_without_false_volume_fill():
    e=engine();e.plan_cash_day_orders({'A':bar()},state(),pd.Timestamp('2023-03-31'))
    assert not e.plan_cash_day_orders({'A':dict(bar(),vcp_known=0.,vcp_setup=0.,high=106.,vcp_volume=160.)},state(),pd.Timestamp('2023-04-03'))
    assert not e.pending


@pytest.mark.parametrize('age,kind',[(5,'sell_stop'),(6,'sell_open')])
def test_grace_matches_source_five_elapsed_sessions(age,kind):
    pos=dict(size=7.,held_bars=age,campaign=dict(id='first',metadata=dict(stop=90.,pivot=105.)))
    order=engine().plan_cash_day_orders({'A':dict(bar(),close=70.)},state({'A':pos}),pd.Timestamp('2023-04-10'))[0]
    assert order['kind']==kind and order['campaign_id']=='first' and order['quantity']==7


def test_market_gate_does_not_backdate_or_arm_new_setup():
    e=engine()
    assert not e.plan_cash_day_orders({'A':dict(bar(),vcp_regime=0.)},state(),pd.Timestamp('2023-03-31'))
    assert not e.pending
