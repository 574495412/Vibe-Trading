"""Funded unit identity, actual-fill ladders, gaps, stops and native cash."""
from copy import deepcopy
import math
import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine
from tests.test_cash_day_orders import fixture,run

def ladder(**changes):
    order=dict(id='A-units',symbol='A.US',kind='unit_ladder',quantity=2,price=105.,step_distance=5.,
        protective_distance=20.,stop_raise_distance=5.,max_units=4,metadata={})
    order.update(changes);return order

def once(order): return lambda bars,state,day:[deepcopy(order)] if state['bootstrap'] else []
def unit_run(planner,frames=None,**config): return run(planner,frames,us_cash_day_units=True,**config)
def wide():
    dates,frames,_=fixture();frames['A.US'].loc[dates[0],['open','high','low','close']]=[104.,125.,103.,120.]
    return dates,frames
def snapshot(e,day):return next(r for r in e._day_journal if r['event']=='unit_plan' and r['date']==str(day.date()))

def test_four_actual_units_and_default_account_cost_basis():
    d,f=wide();e=unit_run(once(ladder()),f)
    fills=[x for x in e.fill_records if x.timestamp==d[0]]
    assert [x.action for x in fills]==['open','increase','increase','increase']
    assert [x.execution_price for x in fills]==[105.,110.,115.,120.]
    book=snapshot(e,d[0])['positions']['A.US']['campaign']
    assert [u['stop']for u in book['units']]==[100.]*4
    assert snapshot(e,d[0])['positions']['A.US']['entry_price']==112.5
    assert book['added_units']==4 and sum(u['quantity']for u in book['units'])==8

def test_next_add_uses_actual_slipped_fill_not_trigger():
    d,f=wide();e=unit_run(once(ladder(intraday_ordering='adds_then_stops')),f,slippage_us=.01)
    buys=[x for x in e.fill_records if x.action in ('open','increase')]
    expected=105.*1.01
    for fill in buys:
        assert fill.execution_price==pytest.approx(expected);expected=(expected+5.)*1.01

def test_gap_actual_fill_yields_distinct_old_and_new_stops():
    d,f=wide();f['A.US'].loc[d[0],['high','close']]=[105.,104.]
    f['A.US'].loc[d[1],['open','high','low','close']]=[130.,131.,125.,130.]
    def plan(bars,state,day):
        if state['bootstrap']:return [ladder()]
        if day==d[0]:return [ladder(id='add-gap',campaign_id='A-units',price=110.)]
        return []
    e=unit_run(plan,f);book=snapshot(e,d[1])['positions']['A.US']['campaign']
    assert [u['entry_price']for u in book['units']]==[105.,130.]
    assert [u['stop']for u in book['units']]==[90.,110.]

def test_partial_unit_stop_keeps_other_units_and_cash_settlement():
    d,f=wide();f['A.US'].loc[d[0],['high','close']]=[105.,104.]
    f['A.US'].loc[d[1],['open','high','low','close']]=[130.,131.,125.,130.]
    f['A.US'].loc[d[2],['open','high','low','close']]=[120.,125.,100.,120.]
    def plan(bars,state,day):
        if state['bootstrap']:return [ladder()]
        if day==d[0]:return [ladder(id='gap',campaign_id='A-units',price=110.)]
        return []
    e=unit_run(plan,f);fill=next(x for x in e.fill_records if x.timestamp==d[2])
    assert fill.action=='reduce' and fill.signed_quantity==-2 and fill.execution_price==110.
    held=snapshot(e,d[2])['positions']['A.US'];assert held['size']==2 and held['campaign']['units'][0]['entry_price']==105.
    assert e._cash_journal[2]['available_cash']==4530.

def test_group_same_stop_is_one_native_sale_and_minimum_fee():
    d,f=wide();f['A.US'].loc[d[1],['open','high','low','close']]=[95.,100.,90.,95.]
    e=unit_run(once(ladder()),f,us_minimum_fee=1.)
    sells=[x for x in e.fill_records if x.timestamp==d[1]]
    assert len(sells)==1 and sells[0].signed_quantity==-8 and sells[0].execution_price==95. and sells[0].fee==1.
    assert len(next(r for r in e._day_journal if r['event']=='unit_sell')['units'])==4

def test_default_ambiguous_add_stop_rejected_before_any_fill(monkeypatch):
    d,f=wide();f['A.US'].loc[d[0],'low']=80.
    def forbidden(*a,**k):raise AssertionError('No native financial commit before rejection')
    monkeypatch.setattr(GlobalEquityEngine,'_execute_open_order',forbidden)
    with pytest.raises(ValueError,match='UNKNOWN_NATIVE_UNIT_INTRADAY_ORDERING'):unit_run(once(ladder()),f)

def test_explicit_adds_then_stops_records_modeled_four_buys_and_sale():
    d,f=wide();f['A.US'].loc[d[0],'low']=80.
    e=unit_run(once(ladder(intraday_ordering='adds_then_stops')),f)
    fills=[x for x in e.fill_records if x.timestamp==d[0]]
    assert [x.signed_quantity for x in fills]==[2,2,2,2,-8]
    assert fills[-1].execution_price==100.
    assert snapshot(e,d[0])['positions']=={}

def test_gap_single_entry_stop_is_unambiguous():
    d,f=wide();f['A.US'].loc[d[0],['open','high','low','close']]=[130.,132.,100.,120.]
    e=unit_run(once(ladder()),f);fills=[x for x in e.fill_records if x.timestamp==d[0]]
    assert [x.execution_price for x in fills]==[130.,110.]

def test_unfunded_ambiguous_ladder_expires_without_borrowing():
    d,f=wide();f['A.US'].loc[d[0],'low']=80.
    e=unit_run(once(ladder()),f,initial_cash=50.)
    assert not e.fill_records

def test_ladder_cash_and_risk_budgets_only_reduce_units():
    d,f=wide();e=unit_run(once(ladder(quantity=100,unit_risk_budget=25.,unit_cash_budget=110.)),f,initial_cash=500.)
    buys=[x for x in e.fill_records if x.action in ('open','increase')]
    assert [x.signed_quantity for x in buys]==[1,1]
    assert min(r['available_cash']for r in e._cash_journal)>=0

def test_opening_buys_of_other_symbol_precede_intraday_adds():
    d,f=wide();f['A.US'].loc[d[0],['open','low']]=[105.,104.]
    b=f['A.US'].copy();b[['open','high','low','close']]=[105.,106.,104.,105.];f['B.US']=b
    def planner(bars,state,day):return [ladder(quantity=1),ladder(id='B-units',symbol='B.US',quantity=1)]if state['bootstrap']else[]
    e=unit_run(planner,f,initial_cash=220.)
    buys=[x for x in e.fill_records if x.action in ('open','increase')]
    assert [x.symbol for x in buys]==['A.US','B.US']

def test_channel_open_exits_all_units_and_cancels_same_campaign_add():
    d,f=wide()
    def planner(bars,state,day):
        if state['bootstrap']:return[ladder()]
        if day==d[0]:return[dict(id='channel',kind='unit_exit',symbol='A.US',campaign_id='A-units',mode='open'),ladder(id='more',campaign_id='A-units',price=125.)]
        return[]
    e=unit_run(planner,f);fill=next(x for x in e.fill_records if x.timestamp==d[1])
    assert fill.action=='close' and fill.signed_quantity==-8
    assert any(r.get('status')=='cancel_campaign_changed'for r in e._day_journal)

def test_channel_intraday_exit_ambiguity_is_not_ignored():
    d,f=wide();f['A.US'].loc[d[0],['high','close']]=[105.,104.]
    f['A.US'].loc[d[1],['open','high','low','close']]=[108.,115.,100.,108.]
    def planner(bars,state,day):
        if state['bootstrap']:return[ladder()]
        if day==d[0]:return[ladder(id='more',campaign_id='A-units',price=110.),dict(id='channel',kind='unit_exit',symbol='A.US',campaign_id='A-units',mode='stop',price=103.)]
        return[]
    with pytest.raises(ValueError,match='UNKNOWN_NATIVE_UNIT_INTRADAY_ORDERING'):unit_run(planner,f)

def test_future_mutation_does_not_change_prior_plan_or_first_fills():
    d,f=wide();a=unit_run(once(ladder()),f);changed=deepcopy(f);changed['A.US'].loc[d[1]:,['open','high','low','close']]*=10
    b=unit_run(once(ladder()),changed)
    assert a._day_journal[0]==b._day_journal[0]
    assert [(x.execution_price,x.signed_quantity,x.fee)for x in a.fill_records if x.timestamp==d[0]]==[(x.execution_price,x.signed_quantity,x.fee)for x in b.fill_records if x.timestamp==d[0]]

def test_detached_planner_snapshot_cannot_change_live_units():
    d,f=wide()
    def planner(bars,state,day):
        if state['bootstrap']:return[ladder()]
        if state['positions']:
            p=state['positions']['A.US'];p['campaign']['units'][0]['quantity']=999;p['campaign']['units'][0]['stop']=999
        return[]
    e=unit_run(planner,f);assert all(x.signed_quantity!=999 for x in e.fill_records)

def test_terminal_native_close_reconciles_unit_book():
    d,f=wide();f['A.US'].loc[d[1]:,['open','high','low','close']]=[120.,125.,110.,120.]
    e=unit_run(once(ladder()),f);assert not e._day_units.books and not e.positions
    assert any(r['event']=='unit_native_close' and r['reason']=='end_of_backtest'for r in e._day_journal)

def test_intraday_created_stop_never_fills_at_earlier_open():
    d,f=wide();e=unit_run(once(ladder(intraday_ordering='adds_then_stops')),f,slippage_us=.01)
    sells=[r for r in e._day_journal if r['event']=='unit_sell' and r['date']==str(d[0].date())]
    assert sells and sells[0]['raw_fill_price']>f['A.US'].loc[d[0],'open']
    assert sells[0]['raw_fill_price']==pytest.approx(sells[0]['units'][0]['stop'])

def test_opening_unit_sale_stays_locked_for_other_symbol_entry():
    d,f=wide();f['A.US'].loc[d[0],['high','close']]=[105.,104.]
    f['A.US'].loc[d[1],['open','high','low','close']]=[80.,90.,75.,80.]
    b=f['A.US'].copy();b[['open','high','low','close']]=[100.,101.,95.,100.];f['B.US']=b
    def plan(bars,state,day):
        if state['bootstrap']:return[ladder(quantity=5)]
        if day==d[0]:return[ladder(id='B',symbol='B.US',quantity=10,price=100.,max_units=1)]
        return[]
    e=unit_run(plan,f,initial_cash=1000.)
    fills=[x for x in e.fill_records if x.timestamp==d[1]]
    assert [(x.symbol,x.signed_quantity)for x in fills]==[('A.US',-5),('B.US',4)]
    assert min(r['available_cash']for r in e._cash_journal)>=0

def test_stop_persists_without_new_day_request():
    d,f=wide();f['A.US'].loc[d[2],['open','high','low','close']]=[95.,100.,90.,95.]
    e=unit_run(once(ladder()),f)
    assert any(x.action=='close' and x.timestamp==d[1] for x in e.fill_records)  # default next open100 touches raised100

def test_wrong_last_fill_add_trigger_rejects_at_close():
    d,f=wide();f['A.US'].loc[d[0],['high','close']]=[105.,104.]
    def plan(bars,state,day):
        if state['bootstrap']:return[ladder()]
        if day==d[0]:return[ladder(id='bad-add',campaign_id='A-units',price=109.)]
        return[]
    with pytest.raises(ValueError,match='last actual fill'):unit_run(plan,f)

def test_cumulative_unit_ceiling_survives_next_day_new_order():
    d,f=wide();f['A.US'].loc[d[1]:,['open','high','low','close']]=[125.,140.,120.,130.]
    def plan(bars,state,day):
        if state['bootstrap']:return[ladder()]
        if day==d[0]:return[ladder(id='over-limit',campaign_id='A-units',price=125.)]
        return[]
    e=unit_run(plan,f);assert len([x for x in e.fill_records if x.action in ('open','increase')])==4

def test_unknown_held_quote_stops_without_backfill():
    d,f=wide();f['A.US']=f['A.US'].drop(index=d[1])
    with pytest.raises(ValueError,match='MISSING_HELD_SECURITY_BAR'):unit_run(once(ladder()),f)

def test_held_nondividend_action_cannot_silently_reuse_unit_prices():
    d,f=wide()
    with pytest.raises(ValueError,match='UNKNOWN_NATIVE_UNIT_(CORPORATE_ACTION|IDENTITY)'):
        unit_run(once(ladder()),f,us_corporate_actions=[dict(date=str(d[1].date()),kind='split',symbol='A.US',ratio=2.,source='synthetic')])

def test_new_unit_mode_cannot_accept_old_aggregate_order_kind():
    from tests.test_cash_day_orders import buy
    with pytest.raises(ValueError,match='Unsupported unit order kind'):unit_run(once(buy()))

@pytest.mark.parametrize('change',[
    {'max_units':5},{'max_units':True},{'quantity':True},{'quantity':0},{'price':float('nan')},
    {'protective_distance':0.},{'protective_distance':5.},{'stop_raise_distance':6.},
    {'unit_risk_budget':0.},{'unit_cash_budget':float('inf')},{'intraday_ordering':'optimistic'},
    {'campaign_id':'not-funded'},{'mystery':1},{'metadata':{'unknown':float('nan')}},
])
def test_invalid_unit_contracts_reject_at_prior_close(change):
    with pytest.raises((ValueError,TypeError)):unit_run(once(ladder(**change)))

@pytest.mark.parametrize('cfg',[{'us_cash_day_units':'yes'},{'us_cash_day_units':True,'us_cash_day_orders':False},{'us_cash_day_units':True,'us_cash_day_split_rebase':True}])
def test_unit_opt_in_is_strict(cfg):
    _,_,base=fixture();base.update(cfg)
    with pytest.raises(ValueError,match='us_cash_day_units'):GlobalEquityEngine(base)
