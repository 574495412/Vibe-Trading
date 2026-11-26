"""Causal market-open entries,immediate protection and opt-in split units."""
import pandas as pd
import pytest

from tests.test_cash_day_orders import run,fixture,sell


def entry(**extra):
    return dict(id='open-entry',symbol='A.US',kind='buy_open',quantity=100,
                protective_stop=90.,risk_budget=75.,cash_budget=1250.,
                metadata={'stop':90.,'pivot':99.},unit_price_fields=['stop','pivot'],**extra)


def planner(bars,state,day):
    if state['bootstrap']:return [entry()]
    return [sell(p,day,price=p['campaign']['metadata']['stop']) for p in state['positions'].values()]


def test_open_entry_uses_actual_open_and_price_risk_cap():
    engine=run(planner,slippage_us=.001,us_commission=.003,us_minimum_fee=1.)
    fill=engine.fill_records[0]
    assert fill.execution_price==pytest.approx(100.1)
    assert fill.signed_quantity==7
    assert fill.signed_quantity*(fill.execution_price-90)<=75
    assert fill.fee==pytest.approx(7*100.1*.003)
    assert fill.reason=='cash_day_buy_open'


def test_gap_up_reduces_quantity_instead_of_preserving_close_based_risk():
    dates,frames,_=fixture();frames['A.US'].loc[dates[0],['open','high','low','close']]=[120.,125.,118.,121.]
    engine=run(planner,frames)
    assert engine.fill_records[0].execution_price==120.
    assert engine.fill_records[0].signed_quantity==2


def test_gap_below_stop_cancels_unfunded_entry():
    dates,frames,_=fixture();frames['A.US'].loc[dates[0],['open','high','low','close']]=[85.,100.,80.,95.]
    engine=run(planner,frames)
    assert not engine.fill_records
    assert any(r.get('status')=='expire_open_not_above_protective_stop' for r in engine._day_journal)


def test_entry_day_stop_is_active_after_market_open():
    dates,frames,_=fixture();frames['A.US'].loc[dates[0],'low']=85.
    engine=run(planner,frames,slippage_us=.001,us_commission=.003)
    fills=engine.fill_records
    assert len(fills)==2 and fills[0].timestamp==fills[1].timestamp==dates[0]
    assert fills[1].reason=='cash_day_entry_stop'
    assert fills[1].execution_price==pytest.approx(89.91)
    assert fills[1].signed_quantity==-fills[0].signed_quantity
    assert not engine.positions


def test_budgets_cash_fitting_and_terminal_fees_remain_native():
    def small(bars,state,day):return [dict(entry(),risk_budget=1e6,cash_budget=1e6)] if state['bootstrap'] else []
    engine=run(small,initial_cash=250.,slippage_us=.001,us_commission=.003)
    assert engine.fill_records[0].signed_quantity==2
    assert min(r['available_cash'] for r in engine._cash_journal)>=0


def test_integer_forward_split_rebases_stop_and_actual_campaign_quantity_once():
    dates,frames,_=fixture();frames['A.US'].loc[dates[1]:,['open','high','low','close']]/=2
    frames['A.US'].loc[dates[2],['open','high','low','close']]=[44.,46.,42.,44.]
    engine=run(planner,frames,us_cash_day_split_rebase=True,
        us_corporate_actions=[dict(symbol='A.US',kind='split',date=str(dates[1].date()),ratio=2.,source='fixture')])
    assert engine.fill_records[0].signed_quantity==7
    exit_fill=next(f for f in engine.fill_records if f.action=='close')
    assert exit_fill.signed_quantity==-14 and exit_fill.execution_price==44.
    records=[r for r in engine._day_journal if r['event']=='split_rebase']
    assert len(records)==1 and records[0]['ratio']==2.
    prior=next(r for r in engine._day_journal if r['event']=='plan' and r['date']==str(dates[0].date()))
    assert prior['orders'][0]['price']==90. and prior['orders'][0]['quantity']==7
    after=next(r for r in engine._day_journal if r['event']=='plan' and r['date']==str(dates[1].date()))
    assert after['orders'][0]['price']==45.


def test_default_split_guard_and_undeclared_metadata_remain_unknown():
    dates,frames,_=fixture();event=dict(symbol='A.US',kind='split',date=str(dates[1].date()),ratio=2.,source='fixture')
    with pytest.raises(ValueError,match='UNKNOWN_DAY_ORDER_ACTION_UNITS'):
        run(planner,frames,us_corporate_actions=[event])
    def no_fields(bars,state,day):
        if state['bootstrap']:return [dict(entry(),unit_price_fields=[])]
        return [sell(p,day,price=90.) for p in state['positions'].values()]
    with pytest.raises(ValueError,match='UNKNOWN_DAY_ORDER_ACTION_UNITS'):
        run(no_fields,frames,us_cash_day_split_rebase=True,us_corporate_actions=[event])


@pytest.mark.parametrize('extra',[{'protective_stop':0},{'risk_budget':float('nan')},
    {'cash_budget':True},{'unit_price_fields':['absent']},{'unit_price_fields':[{}]}])
def test_malformed_entry_protection_or_declared_units_reject(extra):
    def invalid(bars,state,day):return [dict(entry(),**extra)] if state['bootstrap'] else []
    with pytest.raises(ValueError):run(invalid)


def test_risk_budget_requires_stop_and_split_optin_requires_day_mode():
    def invalid(bars,state,day):
        order=entry();order.pop('protective_stop')
        return [order] if state['bootstrap'] else []
    with pytest.raises(ValueError,match='requires a protective stop'):run(invalid)
    with pytest.raises(ValueError,match='split_rebase'):run(planner,us_cash_day_orders=False,us_cash_day_split_rebase=True)
