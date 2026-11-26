import pandas as pd
import pytest
from tests.test_cash_day_orders import fixture,run,sell
from tests.test_cash_day_open import entry


def planner(bars,state,day):
    if state['bootstrap']:return [dict(entry(),risk_budget=80.)]
    return [sell(p,day,price=p['campaign']['metadata']['stop']) for p in state['positions'].values()]


def split_frames():
    dates,frames,_=fixture()
    frames['A.US'].loc[dates[1]:,['open','high','low','close']]/=1.5
    frames['A.US'].loc[dates[2],['open','high','low','close']]=[61.,63.,59.,61.]
    event=dict(symbol='A.US',kind='split',date=str(dates[1].date()),ratio=1.5,source='synthetic3for2')
    return dates,frames,event


def test_three_for_two_integral_entitlement_rebases_native_actual_shares_and_stop():
    dates,frames,event=split_frames()
    e=run(planner,frames,us_cash_day_split_rebase=True,us_cash_day_integral_entitlement_rebase=True,
          us_corporate_actions=[event])
    assert e.fill_records[0].signed_quantity==8
    exit=next(f for f in e.fill_records if f.action=='close')
    assert exit.signed_quantity==-12 and exit.execution_price==60.
    plans=[r for r in e._day_journal if r['event']=='plan']
    assert plans[1]['orders'][0]['price']==90. and plans[1]['orders'][0]['quantity']==8
    assert plans[2]['orders'][0]['price']==60. and plans[2]['orders'][0]['quantity']==12


def test_original_integer_ratio_flag_still_rejects_three_for_two():
    _,frames,event=split_frames()
    with pytest.raises(ValueError,match='UNKNOWN_DAY_ORDER_ACTION_UNITS'):
        run(planner,frames,us_cash_day_split_rebase=True,us_corporate_actions=[event])


def test_fractional_actual_entitlement_never_gets_rounded_by_day_policy():
    _,frames,event=split_frames()
    def odd(bars,state,day):
        if state['bootstrap']:return [dict(entry(),risk_budget=70.)]
        return [sell(p,day,price=p['campaign']['metadata']['stop']) for p in state['positions'].values()]
    with pytest.raises(ValueError):
        run(odd,frames,us_cash_day_split_rebase=True,us_cash_day_integral_entitlement_rebase=True,
            us_corporate_actions=[event])


def test_integral_entitlement_flag_requires_explicit_native_split_contract():
    with pytest.raises(ValueError,match='integral_entitlement'):
        run(planner,us_cash_day_integral_entitlement_rebase=True)
