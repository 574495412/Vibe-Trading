"""Stop-market gap/protection/ambiguity and native cash regression cases."""
from copy import deepcopy
import math
import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine
from tests.test_cash_day_orders import fixture,run,buy,sell

def entry(**changes):
    x=dict(id='stop-entry',symbol='A.US',kind='buy_stop',quantity=10,price=105.,metadata={});x.update(changes);return x
def once(x):return lambda bars,state,day:[deepcopy(x)]if state['bootstrap']else []
def resolved(e):return next(r for r in e._day_journal if r['event']=='resolve')

def test_intraday_trigger_has_slippage_and_no_limit_ceiling():
    e=run(once(entry()),slippage_us=.001,us_commission=.003,us_minimum_fee=1.);f=e.fill_records[0]
    assert f.execution_price==pytest.approx(105.*1.001)and f.signed_quantity==10
    assert f.fee==pytest.approx(10*f.execution_price*.003)
    assert f.reason=='cash_day_buy_stop'and f.timestamp==pd.Timestamp('2021-03-01')
    assert resolved(e)['raw_fill_price']==105.and not resolved(e)['entry_at_open']

def test_gap_open_and_actual_fixed_stop_risk():
    d,f,_=fixture();f['A.US'].loc[d[0],['open','high','low','close']]=[120.,125.,118.,121.]
    e=run(once(entry(quantity=100,protective_stop=90.,risk_budget=75.)),f)
    assert e.fill_records[0].execution_price==120.and e.fill_records[0].signed_quantity==2
    assert resolved(e)['entry_at_open']

def test_untouched_expires_despite_later_touch():
    d,f,_=fixture();f['A.US'].loc[d[0],'high']=104.99;e=run(once(entry()),f)
    assert not e.fill_records and resolved(e)['status']=='expire_untouched'

def test_slipped_entry_cash_and_risk_budgets():
    e=run(once(entry(quantity=100,protective_stop=90.,risk_budget=75.,cash_budget=1000.)),slippage_us=.001,us_commission=.003)
    f=e.fill_records[0];assert f.signed_quantity==math.floor(75/(f.execution_price-90.))
    assert f.signed_quantity*f.execution_price<=1000.and min(r['available_cash']for r in e._cash_journal)>=0

def test_distance_is_from_actual_funded_entry():
    e=run(once(entry(quantity=100,protective_distance=20.,risk_budget=75.)),slippage_us=.001)
    assert e.fill_records[0].signed_quantity==3
    assert resolved(e)['entry_protective_stop']==pytest.approx(e.fill_records[0].execution_price-20.)

def test_ambiguous_default_rejects_before_any_commit(monkeypatch):
    d,f,_=fixture();f['A.US'].loc[d[0],'low']=85.
    def forbidden(*a,**k):raise AssertionError('Reject must precede native commit')
    monkeypatch.setattr(GlobalEquityEngine,'_execute_open_order',forbidden)
    with pytest.raises(ValueError,match='UNKNOWN_DAY_STOP_ENTRY_ORDERING'):run(once(entry(protective_stop=90.)),f)

def test_explicit_entry_then_stop_has_two_fills_and_recorded_ambiguity():
    d,f,_=fixture();f['A.US'].loc[d[0],'low']=85.
    e=run(once(entry(quantity=5,protective_stop=90.,intraday_stop_ordering='entry_then_stop')),f)
    assert [r.execution_price for r in e.fill_records]==[105.,90.]
    assert [r.signed_quantity for r in e.fill_records]==[5,-5]
    assert all(r.timestamp==d[0]for r in e.fill_records)
    assert resolved(e)['ambiguous_entry_stop']and resolved(e)['fill_count']==2

def test_open_gap_stop_has_no_intraday_ordering_assumption():
    d,f,_=fixture();f['A.US'].loc[d[0],['open','high','low','close']]=[120.,125.,80.,100.]
    e=run(once(entry(quantity=5,protective_stop=90.)),f)
    assert [r.execution_price for r in e.fill_records]==[120.,90.]
    assert not resolved(e)['ambiguous_entry_stop']

def test_unaffordable_ambiguous_order_has_no_false_error_or_fill():
    d,f,_=fixture();f['A.US'].loc[d[0],'low']=85.
    e=run(once(entry(protective_stop=90.)),f,initial_cash=50.)
    assert not e.fill_records and resolved(e)['status']=='expire_insufficient_settled_cash'

def test_cash_fitter_never_increases_intent_or_borrows():
    e=run(once(entry(quantity=100)),initial_cash=250.,slippage_us=.001,us_commission=.003)
    assert e.fill_records[0].signed_quantity==2 and resolved(e)['order']['quantity']==100
    assert min(r['available_cash']for r in e._cash_journal)>=0

def test_sale_proceeds_stay_locked_for_same_session_stop_buy():
    d,f,_=fixture();b=f['A.US'].copy();b[['open','high','low','close']]=[60.,65.,55.,60.];f['B.US']=b
    def planner(bars,state,day):
        if state['bootstrap']:return [entry(quantity=5)]
        if day==d[0]:return [sell(state['positions']['A.US'],day,kind='sell_open'),entry(id='B-entry',symbol='B.US',quantity=10,price=60.)]
        return []
    e=run(planner,f,initial_cash=1000.)
    assert next(r for r in e.fill_records if r.symbol=='B.US'and r.action=='open').signed_quantity==7
    assert e._cash_journal[1]['available_cash']==55.

def test_gap_stop_entry_precedes_prior_intraday_limit():
    d,f,_=fixture();f['A.US'].loc[d[0],['open','high','low','close']]=[108.,110.,95.,105.]
    b=f['A.US'].copy();b[['open','high','low','close']]=[95.,100.,94.,95.];f['B.US']=b
    def planner(bars,state,day):return [buy(quantity=1),entry(symbol='B.US',quantity=1,price=90.)]if state['bootstrap']else []
    e=run(planner,f,initial_cash=180.);assert [r.symbol for r in e.fill_records if r.action=='open']==['B.US']

def test_gap_sell_stop_is_open_phase_before_gap_buy_stop_and_keeps_cash_lock():
    d,f,_=fixture();f['A.US'].loc[d[1],['open','high','low','close']]=[80.,100.,75.,80.]
    b=f['A.US'].copy();b[['open','high','low','close']]=[60.,65.,55.,60.];f['B.US']=b
    def planner(bars,state,day):
        if state['bootstrap']:return [entry(quantity=5)]
        if day==d[0]:return [entry(id='B-entry',symbol='B.US',quantity=10,price=60.),sell(state['positions']['A.US'],day,price=90.)]
        return []
    e=run(planner,f,initial_cash=1000.)
    fills=[r for r in e.fill_records if r.timestamp==d[1]]
    assert [(r.symbol,r.action)for r in fills]==[('A.US','close'),('B.US','open')]
    assert fills[1].signed_quantity==7

def test_held_campaign_still_cannot_be_increased():
    with pytest.raises(ValueError,match='increase a held campaign'):run(lambda bars,state,day:[entry(id=str(day.date()))])

def test_actual_future_bars_leave_prior_plan_and_entry_unchanged():
    d,f,_=fixture();a=run(once(entry()),f);later=deepcopy(f);later['A.US'].loc[d[1]:,['open','high','low','close']]*=10;b=run(once(entry()),later)
    assert a._day_journal[0]==b._day_journal[0]
    for k in ['execution_price','signed_quantity','fee','timestamp','reason']:assert getattr(a.fill_records[0],k)==getattr(b.fill_records[0],k)

@pytest.mark.parametrize('changes',[
    {'price':0.},{'price':float('nan')},{'quantity':True},{'protective_distance':0.},
    {'protective_distance':105.},{'protective_stop':105.},{'protective_stop':90.,'protective_distance':20.},
    {'risk_budget':10.},{'intraday_stop_ordering':'optimistic'},{'intraday_stop_ordering':[]},
    {'intraday_stop_ordering':{}},{'kind':'buy_open','protective_distance':20.},
    {'kind':'buy_limit','intraday_stop_ordering':'entry_then_stop'},
])
def test_bad_request_rejects_at_prior_close(changes):
    with pytest.raises(ValueError):run(once(entry(**changes)))

def test_missing_unheld_quote_expires_without_future_backfill():
    d,f,_=fixture();f['A.US']=f['A.US'].drop(index=d[0]);e=run(once(entry()),f)
    assert not e.fill_records and resolved(e)['status']=='expire_unknown_unheld_quote'
